"""Tests for collect_snapshot() and print_report() in system_info.py.

Run from the agent folder:  python -m unittest test_system_info -v
"""

import io
import json
import os
import time
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone

from system_info import collect_snapshot, print_report


class TestSnapshotJson(unittest.TestCase):
    def test_first_snapshot_is_json_serialisable(self) -> None:
        # The first snapshot has no previous reading, so throughput fields are None.
        snapshot = collect_snapshot()

        json_text = json.dumps(snapshot)
        restored = json.loads(json_text)

        self.assertEqual(restored, snapshot)
        # Python None becomes JSON null.
        self.assertIn('"upload_mb_s": null', json_text)
        self.assertIsNone(restored["network"]["upload_mb_s"])

    def test_second_snapshot_is_json_serialisable(self) -> None:
        # The second snapshot uses the first one's readings, so throughput is calculated.
        first = collect_snapshot()
        second = collect_snapshot(first)

        restored = json.loads(json.dumps(second))

        self.assertEqual(restored, second)
        self.assertIsInstance(restored["network"]["elapsed_seconds"], float)


class TestSnapshotTimestamp(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # collect_snapshot() takes ~1 second (CPU measurement), so collect once for all tests.
        cls.before = datetime.now(timezone.utc).replace(microsecond=0)
        cls.snapshot = collect_snapshot()
        cls.after = datetime.now(timezone.utc)

    def test_timestamp_is_iso_8601_text_with_utc_offset(self) -> None:
        timestamp = self.snapshot["timestamp"]

        self.assertIsInstance(timestamp, str)
        # e.g. "2026-12-18T03:37:04+00:00"
        self.assertRegex(timestamp, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+00:00$")

    def test_timestamp_includes_timezone_information(self) -> None:
        parsed = datetime.fromisoformat(self.snapshot["timestamp"])

        self.assertIsNotNone(parsed.tzinfo)

    def test_timestamp_represents_utc(self) -> None:
        parsed = datetime.fromisoformat(self.snapshot["timestamp"])

        self.assertEqual(parsed.utcoffset(), timedelta(0))
        # The timestamp is the actual current moment, not local time labelled as UTC.
        self.assertGreaterEqual(parsed, self.before)
        self.assertLessEqual(parsed, self.after)

    def test_timestamp_survives_json_round_trip(self) -> None:
        restored = json.loads(json.dumps(self.snapshot))

        self.assertEqual(restored["timestamp"], self.snapshot["timestamp"])
        self.assertEqual(
            datetime.fromisoformat(restored["timestamp"]),
            datetime.fromisoformat(self.snapshot["timestamp"]),
        )


class TestReportTime(unittest.TestCase):
    def setUp(self) -> None:
        # Pretend this machine is set to UTC+8 so the expected local time is predictable.
        self.original_tz = os.environ.get("TZ")
        os.environ["TZ"] = "Etc/GMT-8"  # POSIX sign is reversed: GMT-8 means UTC+08:00.
        time.tzset()

    def tearDown(self) -> None:
        if self.original_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = self.original_tz
        time.tzset()

    def test_report_header_shows_local_time(self) -> None:
        snapshot = {
            "timestamp": "2026-12-18T03:37:04+00:00",
            "system": {"hostname": "montra-dev", "os": "Linux"},
            "cpu": {"usage_percent": 7.5, "logical_cores": 8, "physical_cores": 4},
            "memory": {"total_gb": 15.5, "used_gb": 3.21, "available_gb": 11.87, "usage_percent": 23.4},
            "disk": {"path": "/", "total_gb": 100.0, "used_gb": 12.4, "free_gb": 87.6, "usage_percent": 12.4},
            "network": {
                "bytes_sent": 1,
                "bytes_received": 2,
                "elapsed_seconds": None,
                "upload_mb_s": None,
                "download_mb_s": None,
            },
        }

        output = io.StringIO()
        with redirect_stdout(output):
            print_report(snapshot)

        self.assertIn("=== Montra System Snapshot (2026-12-18 11:37:04) ===", output.getvalue())


if __name__ == "__main__":
    unittest.main()


class TestSnapshotCounters(unittest.TestCase):
    def test_snapshot_keeps_raw_counters_for_the_next_rates(self) -> None:
        snapshot = collect_snapshot()

        self.assertEqual(
            snapshot["counters"]["network"],
            {
                "bytes_sent": snapshot["network"]["bytes_sent"],
                "bytes_received": snapshot["network"]["bytes_received"],
            },
        )

    def test_rates_use_the_previous_snapshots_counters(self) -> None:
        first = collect_snapshot()
        # Pretend 1 MB was sent since the previous snapshot by lowering its counter.
        first["counters"]["network"] = dict(first["counters"]["network"])
        first["counters"]["network"]["bytes_sent"] -= 1_000_000

        second = collect_snapshot(first)

        elapsed = second["network"]["elapsed_seconds"]
        self.assertGreaterEqual(second["network"]["upload_mb_s"], 1 / elapsed)

    def test_counter_reset_gives_no_rate(self) -> None:
        first = collect_snapshot()
        first["counters"]["network"] = {"bytes_sent": 10**15, "bytes_received": 10**15}

        second = collect_snapshot(first)

        self.assertIsNone(second["network"]["upload_mb_s"])
        self.assertIsNone(second["network"]["download_mb_s"])


class TestCpuInfo(unittest.TestCase):
    def test_one_measurement_gives_usage_and_breakdown(self) -> None:
        from collections import namedtuple
        from unittest.mock import patch

        import system_info

        Times = namedtuple("Times", "user nice system idle iowait irq softirq steal guest guest_nice")
        times = Times(30.0, 0.0, 10.0, 50.0, 8.0, 0.0, 0.0, 2.0, 0.0, 0.0)

        with (
            patch.object(system_info.psutil, "cpu_times_percent", return_value=times) as measure,
            patch("linux_metrics.os.getloadavg", return_value=(2.0, 1.5, 1.0)),
        ):
            cpu = system_info.get_cpu_info()

        # Exactly one blocking 1-second measurement per snapshot, as before.
        measure.assert_called_once_with(interval=1)
        self.assertEqual(cpu["usage_percent"], 42.0)
        self.assertEqual(cpu["iowait_percent"], 8.0)
        self.assertEqual(cpu["steal_percent"], 2.0)
        self.assertEqual(cpu["load_1"], 2.0)

    def test_report_shows_unavailable_load_as_na(self) -> None:
        snapshot = {
            "timestamp": "2026-12-18T03:37:04+00:00",
            "system": {"hostname": "montra-dev", "os": "Linux"},
            "cpu": {
                "usage_percent": 7.5,
                "logical_cores": 8,
                "physical_cores": 4,
                "load_1": None,
                "load_5": None,
                "load_15": None,
                "user_percent": 5.0,
                "system_percent": 2.5,
                "iowait_percent": 0.0,
                "steal_percent": None,
            },
            "memory": {"total_gb": 15.5, "used_gb": 3.21, "available_gb": 11.87, "usage_percent": 23.4},
            "disk": {"path": "/", "total_gb": 100.0, "used_gb": 12.4, "free_gb": 87.6, "usage_percent": 12.4},
            "network": {
                "bytes_sent": 1,
                "bytes_received": 2,
                "elapsed_seconds": None,
                "upload_mb_s": None,
                "download_mb_s": None,
            },
        }

        output = io.StringIO()
        with redirect_stdout(output):
            print_report(snapshot)

        self.assertIn("Load (1/5/15 m):  N/A /", output.getvalue())
        self.assertIn("steal N/A", output.getvalue())
        # A measured zero is shown as zero, not N/A.
        self.assertIn("iowait 0.0%", output.getvalue())


class TestSwapRates(unittest.TestCase):
    def collect_with_swap_counters(self, counters: dict, previous: dict | None = None) -> dict:
        from unittest.mock import patch

        with patch("system_info.read_swap_counters", return_value=counters):
            return collect_snapshot(previous)

    def test_first_snapshot_has_no_swap_rate(self) -> None:
        snapshot = self.collect_with_swap_counters({"swap_in_bytes": 0, "swap_out_bytes": 0})

        self.assertIsNone(snapshot["memory"]["swap_in_mb_s"])
        self.assertIsNone(snapshot["memory"]["swap_out_mb_s"])

    def test_swap_rates_come_from_counter_growth(self) -> None:
        first = self.collect_with_swap_counters({"swap_in_bytes": 0, "swap_out_bytes": 1_000})
        second = self.collect_with_swap_counters(
            {"swap_in_bytes": 6_000_000, "swap_out_bytes": 1_000}, previous=first
        )

        elapsed = second["network"]["elapsed_seconds"]
        self.assertAlmostEqual(second["memory"]["swap_in_mb_s"], 6.0 / elapsed)
        self.assertEqual(second["memory"]["swap_out_mb_s"], 0.0)

    def test_unavailable_swap_activity_is_none(self) -> None:
        unavailable = {"swap_in_bytes": None, "swap_out_bytes": None}
        first = self.collect_with_swap_counters(unavailable)
        second = self.collect_with_swap_counters(unavailable, previous=first)

        self.assertIsNone(second["memory"]["swap_in_mb_s"])
        self.assertIsNone(second["memory"]["swap_out_mb_s"])


class TestDiskIoRates(unittest.TestCase):
    def collect_with_disk_io(self, counters: dict, previous: dict | None = None) -> dict:
        from unittest.mock import patch

        with patch("system_info.read_disk_io_counters", return_value=counters):
            return collect_snapshot(previous)

    @staticmethod
    def io(device, read_bytes, write_bytes, reads, writes) -> dict:
        return {
            "device": device,
            "read_bytes": read_bytes,
            "write_bytes": write_bytes,
            "read_count": reads,
            "write_count": writes,
        }

    def test_first_snapshot_names_the_device_but_has_no_rates(self) -> None:
        disk = self.collect_with_disk_io(self.io("sdd", 0, 0, 0, 0))["disk"]

        self.assertEqual(disk["device"], "sdd")
        for field in ("read_mb_s", "write_mb_s", "read_iops", "write_iops"):
            self.assertIsNone(disk[field], field)

    def test_rates_and_iops_come_from_counter_growth(self) -> None:
        first = self.collect_with_disk_io(self.io("sdd", 0, 0, 0, 0))
        second = self.collect_with_disk_io(self.io("sdd", 12_000_000, 0, 600, 0), previous=first)

        elapsed = second["network"]["elapsed_seconds"]
        self.assertAlmostEqual(second["disk"]["read_mb_s"], 12.0 / elapsed)
        self.assertAlmostEqual(second["disk"]["read_iops"], 600 / elapsed)
        self.assertEqual(second["disk"]["write_mb_s"], 0.0)
        self.assertEqual(second["disk"]["write_iops"], 0.0)

    def test_device_change_gives_no_rates(self) -> None:
        first = self.collect_with_disk_io(self.io("sda", 0, 0, 0, 0))
        second = self.collect_with_disk_io(self.io("sdb", 10**9, 10**9, 10, 10), previous=first)

        self.assertIsNone(second["disk"]["read_mb_s"])
        self.assertIsNone(second["disk"]["write_iops"])

    def test_unavailable_disk_io_is_none(self) -> None:
        unavailable = self.io(None, None, None, None, None)
        first = self.collect_with_disk_io(unavailable)
        second = self.collect_with_disk_io(unavailable, previous=first)

        for field in ("device", "read_mb_s", "write_mb_s", "read_iops", "write_iops"):
            self.assertIsNone(second["disk"][field], field)


class TestInterfaceErrors(unittest.TestCase):
    def test_snapshot_reports_interface_errors_between_samples(self) -> None:
        from unittest.mock import patch

        def counters(dropin: int) -> dict:
            return {"interfaces": {"eth0": {"errin": 0, "errout": 0, "dropin": dropin, "dropout": 0}}}

        with patch("system_info.read_interface_counters", return_value=counters(100)):
            first = collect_snapshot()
        with patch("system_info.read_interface_counters", return_value=counters(103)):
            second = collect_snapshot(first)

        self.assertIsNone(first["network"]["interfaces"][0]["drops_in"])
        self.assertEqual(
            second["network"]["interfaces"],
            [{"name": "eth0", "errors_in": 0, "errors_out": 0, "drops_in": 3, "drops_out": 0}],
        )

    def test_report_shows_unavailable_interfaces_as_na(self) -> None:
        snapshot = collect_snapshot()
        snapshot["network"]["interfaces"] = None

        output = io.StringIO()
        with redirect_stdout(output):
            print_report(snapshot)

        self.assertIn("Interfaces:       N/A", output.getvalue())


class TestSmallValueFormatting(unittest.TestCase):
    def test_small_swap_is_never_printed_as_zero(self) -> None:
        from system_info import format_small_gb, format_small_percent

        self.assertEqual(format_small_gb(495_616 / 1024**3), "0.47 MB")
        self.assertEqual(format_small_gb(2048 / 1024**3), "2 KB")
        self.assertEqual(format_small_gb(0.25), "0.25 GB")
        self.assertEqual(format_small_gb(0.0), "0.00 GB")
        self.assertEqual(format_small_gb(None), "N/A")
        self.assertEqual(format_small_percent(0.0230789), "0.023%")
        self.assertEqual(format_small_percent(12.5), "12.5%")
        self.assertEqual(format_small_percent(0.0), "0.0%")
        self.assertEqual(format_small_percent(None), "N/A")
