"""Tests for linux_metrics.py. psutil and the filesystem are mocked where it matters, so
results don't depend on the machine running the tests.

Run from the agent folder:  python -m unittest test_linux_metrics -v
"""

import io
import unittest
from contextlib import redirect_stdout

import psutil

import linux_metrics
from linux_metrics import counter_delta, rate_per_second, safe_collect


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


if __name__ == "__main__":
    unittest.main()
