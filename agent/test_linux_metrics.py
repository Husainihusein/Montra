"""Tests for linux_metrics.py. psutil and the filesystem are mocked where it matters, so
results don't depend on the machine running the tests.

Run from the agent folder:  python -m unittest test_linux_metrics -v
"""

import io
import os
import tempfile
import unittest
from collections import namedtuple
from contextlib import redirect_stdout
from unittest.mock import patch

import psutil

import linux_metrics
from linux_metrics import (
    counter_delta,
    cpu_time_breakdown,
    get_load_average,
    get_swap_usage,
    rate_per_second,
    read_swap_counters,
    safe_collect,
    usage_from_times_percent,
)

# Shaped like psutil.cpu_times_percent() on Linux, and on a platform without iowait/steal.
LinuxCpuTimes = namedtuple(
    "LinuxCpuTimes",
    "user nice system idle iowait irq softirq steal guest guest_nice",
)
BasicCpuTimes = namedtuple("BasicCpuTimes", "user nice system idle")


def linux_times(**values: float) -> LinuxCpuTimes:
    fields = dict.fromkeys(LinuxCpuTimes._fields, 0.0)
    fields.update(values)
    return LinuxCpuTimes(**fields)


class TestRatePerSecond(unittest.TestCase):
    def test_divides_counter_growth_by_elapsed_time(self) -> None:
        self.assertEqual(rate_per_second(1_600, 1_000, 6.0), 100.0)

    def test_no_growth_is_a_real_zero(self) -> None:
        self.assertEqual(rate_per_second(1_000, 1_000, 6.0), 0.0)

    def test_first_snapshot_has_no_rate(self) -> None:
        self.assertIsNone(rate_per_second(1_000, None, None))
        self.assertIsNone(rate_per_second(1_000, None, 6.0))

    def test_unavailable_current_reading_has_no_rate(self) -> None:
        self.assertIsNone(rate_per_second(None, 1_000, 6.0))

    def test_counter_reset_is_unknown_not_negative(self) -> None:
        self.assertIsNone(rate_per_second(10, 1_000, 6.0))

    def test_no_elapsed_time_has_no_rate(self) -> None:
        self.assertIsNone(rate_per_second(1_600, 1_000, 0.0))
        self.assertIsNone(rate_per_second(1_600, 1_000, -1.0))


class TestCounterDelta(unittest.TestCase):
    def test_returns_growth(self) -> None:
        self.assertEqual(counter_delta(15, 12), 3)
        self.assertEqual(counter_delta(12, 12), 0)

    def test_missing_or_reset_counter_is_unknown(self) -> None:
        self.assertIsNone(counter_delta(15, None))
        self.assertIsNone(counter_delta(None, 12))
        self.assertIsNone(counter_delta(3, 12))


class TestSafeCollect(unittest.TestCase):
    def setUp(self) -> None:
        linux_metrics._warned.clear()

    def run_quietly(self, *args):
        output = io.StringIO()
        with redirect_stdout(output):
            result = safe_collect(*args)
        return result, output.getvalue()

    def test_returns_collector_result(self) -> None:
        result, output = self.run_quietly("CPU", lambda: {"load_1": 0.5}, {"load_1": None})

        self.assertEqual(result, {"load_1": 0.5})
        self.assertEqual(output, "")

    def test_unsupported_metric_returns_none_fields(self) -> None:
        for error in (
            OSError("no such file"),
            psutil.AccessDenied(),
            NotImplementedError(),
            AttributeError("no field"),
            KeyError("sda"),
        ):
            with self.subTest(error=type(error).__name__):
                linux_metrics._warned.clear()

                def failing():
                    raise error

                result, _ = self.run_quietly("Disk I/O", failing, {"read_mb_s": None})

                self.assertEqual(result, {"read_mb_s": None})

    def test_warns_once_per_metric(self) -> None:
        def failing():
            raise OSError("missing")

        _, first = self.run_quietly("Swap", failing, {})
        _, second = self.run_quietly("Swap", failing, {})

        self.assertIn("Swap unavailable", first)
        self.assertEqual(second, "")

    def test_returns_a_copy_of_the_fallback(self) -> None:
        unavailable = {"read_mb_s": None}

        def failing():
            raise OSError

        result, _ = self.run_quietly("Disk I/O", failing, unavailable)
        result["read_mb_s"] = 1.0

        self.assertIsNone(unavailable["read_mb_s"])

    def test_programming_errors_are_not_hidden(self) -> None:
        def buggy():
            raise TypeError("bug")

        with self.assertRaises(TypeError):
            self.run_quietly("CPU", buggy, {})



class TestCpuUsage(unittest.TestCase):
    def test_usage_is_everything_except_idle_and_iowait(self) -> None:
        times = linux_times(user=6.0, system=3.0, iowait=20.0, idle=70.0, softirq=1.0)

        self.assertEqual(usage_from_times_percent(times), 10.0)

    def test_usage_is_clamped_when_rounding_overshoots(self) -> None:
        # Each field is rounded to 0.1 by psutil, so idle + iowait can exceed 100 slightly.
        self.assertEqual(usage_from_times_percent(linux_times(idle=60.1, iowait=40.0)), 0.0)

    def test_no_elapsed_cpu_time_is_zero_usage(self) -> None:
        self.assertEqual(usage_from_times_percent(linux_times()), 0.0)

    def test_platform_without_iowait_uses_idle_only(self) -> None:
        times = BasicCpuTimes(user=20.0, nice=0.0, system=5.0, idle=75.0)

        self.assertEqual(usage_from_times_percent(times), 25.0)


class TestCpuTimeBreakdown(unittest.TestCase):
    def test_reports_user_system_iowait_steal(self) -> None:
        times = linux_times(user=40.0, system=10.0, iowait=5.5, steal=2.5, idle=42.0)

        self.assertEqual(
            cpu_time_breakdown(times),
            {"user_percent": 40.0, "system_percent": 10.0, "iowait_percent": 5.5, "steal_percent": 2.5},
        )

    def test_kinds_the_platform_lacks_are_none_not_zero(self) -> None:
        times = BasicCpuTimes(user=20.0, nice=0.0, system=5.0, idle=75.0)

        breakdown = cpu_time_breakdown(times)

        self.assertEqual(breakdown["user_percent"], 20.0)
        self.assertIsNone(breakdown["iowait_percent"])
        self.assertIsNone(breakdown["steal_percent"])


class TestLoadAverage(unittest.TestCase):
    @patch("linux_metrics.os.getloadavg", return_value=(1.23456, 0.5, 0.25))
    def test_reads_1_5_15_minute_load(self, _getloadavg) -> None:
        self.assertEqual(get_load_average(), {"load_1": 1.23, "load_5": 0.5, "load_15": 0.25})

    @patch("linux_metrics.os.getloadavg", side_effect=OSError("Load averages are unobtainable"))
    def test_unobtainable_load_is_none(self, _getloadavg) -> None:
        linux_metrics._warned.clear()
        with redirect_stdout(io.StringIO()):
            result = safe_collect("Load average", get_load_average, linux_metrics.LOAD_UNAVAILABLE)

        self.assertEqual(result, {"load_1": None, "load_5": None, "load_15": None})



Swap = namedtuple("Swap", "total used free percent sin sout")
GIB = 1024**3


class TestSwapUsage(unittest.TestCase):
    @patch("linux_metrics.psutil.swap_memory", return_value=Swap(2 * GIB, GIB // 4, 0, 12.5, 0, 0))
    def test_reports_total_used_and_percent(self, _swap) -> None:
        self.assertEqual(
            get_swap_usage(),
            {"swap_total_gb": 2.0, "swap_used_gb": 0.25, "swap_usage_percent": 12.5},
        )

    @patch("linux_metrics.psutil.swap_memory", return_value=Swap(0, 0, 0, 0.0, 0, 0))
    def test_no_swap_configured_has_no_percentage(self, _swap) -> None:
        usage = get_swap_usage()

        self.assertEqual(usage["swap_total_gb"], 0.0)
        self.assertIsNone(usage["swap_usage_percent"])


class TestSwapCounters(unittest.TestCase):
    def vmstat_file(self, text: str) -> str:
        handle = tempfile.NamedTemporaryFile("w", suffix="vmstat", delete=False)
        handle.write(text)
        handle.close()
        self.addCleanup(os.remove, handle.name)
        return handle.name

    @patch("linux_metrics.os.sysconf", return_value=4096)
    def test_converts_pages_to_bytes(self, _sysconf) -> None:
        path = self.vmstat_file("nr_free_pages 1\npswpin 20\npswpout 124\noom_kill 0\n")

        self.assertEqual(read_swap_counters(path), {"swap_in_bytes": 81920, "swap_out_bytes": 507904})

    @patch("linux_metrics.os.sysconf", return_value=65536)
    def test_uses_the_real_page_size(self, _sysconf) -> None:
        # e.g. ARM64 kernels with 64 KiB pages; psutil would assume 4 KiB.
        path = self.vmstat_file("pswpin 2\npswpout 3\n")

        self.assertEqual(read_swap_counters(path), {"swap_in_bytes": 131072, "swap_out_bytes": 196608})

    def test_missing_counters_are_none_not_zero(self) -> None:
        path = self.vmstat_file("nr_free_pages 1\npgpgin 5\n")

        self.assertEqual(read_swap_counters(path), {"swap_in_bytes": None, "swap_out_bytes": None})

    def test_unreadable_vmstat_gives_none_through_safe_collect(self) -> None:
        linux_metrics._warned.clear()
        with redirect_stdout(io.StringIO()):
            result = safe_collect(
                "Swap activity",
                lambda: read_swap_counters("/nonexistent/vmstat"),
                linux_metrics.SWAP_COUNTERS_UNAVAILABLE,
            )

        self.assertEqual(result, {"swap_in_bytes": None, "swap_out_bytes": None})


if __name__ == "__main__":
    unittest.main()
