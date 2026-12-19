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
    get_inode_usage,
    get_load_average,
    get_swap_usage,
    interface_error_deltas,
    rate_per_second,
    read_disk_io_counters,
    read_interface_counters,
    read_swap_counters,
    resolve_block_device,
    safe_collect,
    select_interfaces,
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



Partition = namedtuple("Partition", "device mountpoint fstype opts")
DiskIo = namedtuple(
    "DiskIo",
    "read_count write_count read_bytes write_bytes read_time write_time "
    "read_merged_count write_merged_count busy_time",
)
StatResult = namedtuple("StatResult", "st_dev")
StatVfs = namedtuple("StatVfs", "f_files f_ffree f_favail")


def disk_io(read_bytes: int = 0, write_bytes: int = 0, reads: int = 0, writes: int = 0) -> DiskIo:
    return DiskIo(reads, writes, read_bytes, write_bytes, 0, 0, 0, 0, 0)


# Keys exactly as psutil.disk_io_counters(perdisk=True) returns them: kernel names from
# /proc/diskstats, whole disks and partitions alike, plus ram/loop devices.
IO_KEYS = {"ram0", "loop0", "sda", "sda1", "sda2", "sdd", "nvme0n1", "nvme0n1p2", "dm-0"}


class TestResolveBlockDevice(unittest.TestCase):
    """The resolved name must be one of the per-disk keys, or None."""

    def setUp(self) -> None:
        self.root = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.root))
        self.sys_dev_block = os.path.join(self.root, "sys", "dev", "block")
        os.makedirs(self.sys_dev_block)

    def sysfs_device(self, major: int, minor: int, kernel_name: str) -> None:
        """Mimic /sys/dev/block/MAJOR:MINOR -> ../../devices/.../<kernel_name>."""
        target = os.path.join(self.root, "sys", "devices", "virtual", kernel_name)
        os.makedirs(target)
        os.symlink(target, os.path.join(self.sys_dev_block, f"{major}:{minor}"))

    def dev_symlink(self, alias: str, kernel_name: str) -> str:
        """Mimic /dev/mapper/<alias> -> ../<kernel_name>; returns the alias path."""
        target = os.path.join(self.root, "dev", kernel_name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        open(target, "w").close()
        alias_path = os.path.join(self.root, "dev", "mapper", alias)
        os.makedirs(os.path.dirname(alias_path), exist_ok=True)
        os.symlink(target, alias_path)
        return alias_path

    def resolve(self, st_dev: int, partitions: list[Partition], keys=IO_KEYS) -> str | None:
        with (
            patch("linux_metrics.os.stat", return_value=StatResult(st_dev)),
            patch("linux_metrics.psutil.disk_partitions", return_value=partitions),
        ):
            return resolve_block_device("/", keys, sys_dev_block=self.sys_dev_block)

    def test_device_number_maps_to_whole_disk_key(self) -> None:
        # This WSL machine: / is /dev/sdd, device 8:48.
        self.sysfs_device(8, 48, "sdd")

        self.assertEqual(self.resolve(os.makedev(8, 48), []), "sdd")

    def test_device_number_maps_to_partition_key(self) -> None:
        self.sysfs_device(259, 2, "nvme0n1p2")

        self.assertEqual(self.resolve(os.makedev(259, 2), []), "nvme0n1p2")

    def test_dev_root_alias_is_resolved_through_sysfs(self) -> None:
        # The mount table says /dev/root, which is not a disk_io_counters key.
        self.sysfs_device(8, 2, "sda2")
        partitions = [Partition("/dev/root", "/", "ext4", "rw")]

        self.assertEqual(self.resolve(os.makedev(8, 2), partitions), "sda2")

    def test_lvm_mapper_symlink_resolves_to_dm_key(self) -> None:
        # No sysfs link for this device number; the mount table's symlink is followed instead.
        mapper = self.dev_symlink("vg-root", "dm-0")
        partitions = [Partition(mapper, "/", "ext4", "rw")]

        self.assertEqual(self.resolve(os.makedev(253, 0), partitions), "dm-0")

    def test_only_the_mount_for_this_path_is_considered(self) -> None:
        partitions = [Partition("/dev/sda1", "/boot", "ext4", "rw")]

        self.assertIsNone(self.resolve(os.makedev(0, 30), partitions))

    def test_name_that_is_not_a_psutil_key_gives_none(self) -> None:
        # e.g. overlay in a container: an anonymous device and a pseudo device name.
        self.sysfs_device(0, 45, "not-a-disk")
        partitions = [Partition("overlay", "/", "overlay", "rw")]

        self.assertIsNone(self.resolve(os.makedev(0, 45), partitions))

    def test_real_root_device_is_a_real_per_disk_key(self) -> None:
        # On the machine running the tests: whatever is resolved must be a psutil key.
        keys = psutil.disk_io_counters(perdisk=True) or {}
        device = resolve_block_device("/", keys.keys())

        if device is None:
            self.skipTest("/ has no block device here (e.g. a container)")
        self.assertIn(device, keys)


class TestReadDiskIoCounters(unittest.TestCase):
    def read(self, per_disk, device: str | None) -> dict:
        with (
            patch("linux_metrics.psutil.disk_io_counters", return_value=per_disk) as counters,
            patch("linux_metrics.resolve_block_device", return_value=device),
        ):
            result = read_disk_io_counters("/")
        counters.assert_called_once_with(perdisk=True)
        return result

    def test_reads_only_the_root_device(self) -> None:
        per_disk = {
            "ram0": disk_io(10**12, 10**12, 10**6, 10**6),
            "loop0": disk_io(10**9, 0, 10**4, 0),
            "sdd": disk_io(3_000, 1_000, 30, 10),
        }

        self.assertEqual(
            self.read(per_disk, "sdd"),
            {"device": "sdd", "read_bytes": 3_000, "write_bytes": 1_000, "read_count": 30, "write_count": 10},
        )

    def test_no_matching_device_gives_none_fields(self) -> None:
        self.assertEqual(self.read({"sda": disk_io()}, None), linux_metrics.DISK_IO_UNAVAILABLE)

    def test_no_disks_reported_gives_none_fields(self) -> None:
        for per_disk in ({}, None):
            with self.subTest(per_disk=per_disk):
                self.assertEqual(self.read(per_disk, None), linux_metrics.DISK_IO_UNAVAILABLE)


class TestInodeUsage(unittest.TestCase):
    @patch("linux_metrics.os.statvfs", return_value=StatVfs(f_files=1_000, f_ffree=750, f_favail=700))
    def test_counts_used_inodes_like_df(self, _statvfs) -> None:
        # df -i uses f_ffree (free for everyone), not f_favail.
        self.assertEqual(
            get_inode_usage("/"),
            {"inodes_total": 1_000, "inodes_used": 250, "inodes_usage_percent": 25.0},
        )

    @patch("linux_metrics.os.statvfs", return_value=StatVfs(f_files=0, f_ffree=0, f_favail=0))
    def test_filesystem_without_inodes_gives_none_not_zero(self, _statvfs) -> None:
        self.assertEqual(get_inode_usage("/"), linux_metrics.INODES_UNAVAILABLE)

    @patch("linux_metrics.os.statvfs", return_value=StatVfs(f_files=1_000, f_ffree=0, f_favail=0))
    def test_full_inode_table_is_100_percent(self, _statvfs) -> None:
        self.assertEqual(get_inode_usage("/")["inodes_usage_percent"], 100.0)

    def test_real_root_filesystem_matches_statvfs(self) -> None:
        usage = get_inode_usage("/")

        if usage["inodes_total"] is None:
            self.skipTest("this filesystem does not report inodes")
        self.assertGreater(usage["inodes_total"], 0)
        self.assertTrue(0 <= usage["inodes_usage_percent"] <= 100)



NicIo = namedtuple(
    "NicIo",
    "bytes_sent bytes_recv packets_sent packets_recv errin errout dropin dropout",
)


def nic(errin: int = 0, errout: int = 0, dropin: int = 0, dropout: int = 0) -> NicIo:
    return NicIo(0, 0, 0, 0, errin, errout, dropin, dropout)


class TestSelectInterfaces(unittest.TestCase):
    def test_skips_loopback_and_container_veths(self) -> None:
        self.assertEqual(select_interfaces(["lo", "eth0", "veth1a2b", "docker0"]), ["eth0", "docker0"])

    def test_physical_interfaces_come_before_bridges(self) -> None:
        names = ["br-0a", "br-0b", "docker0", "wlan0", "ens3"]

        self.assertEqual(select_interfaces(names), ["ens3", "wlan0", "br-0a", "br-0b", "docker0"])

    def test_caps_the_list_without_dropping_physical_interfaces(self) -> None:
        names = [f"br-{i:02d}" for i in range(40)] + ["eth0"]

        selected = select_interfaces(names)

        self.assertEqual(len(selected), linux_metrics.MAX_INTERFACES)
        self.assertEqual(selected[0], "eth0")


class TestInterfaceCounters(unittest.TestCase):
    @patch(
        "linux_metrics.psutil.net_io_counters",
        return_value={"lo": nic(), "eth0": nic(1, 2, 3, 4), "veth9": nic(9, 9, 9, 9)},
    )
    def test_reads_error_and_drop_counters(self, counters) -> None:
        self.assertEqual(
            read_interface_counters(),
            {"interfaces": {"eth0": {"errin": 1, "errout": 2, "dropin": 3, "dropout": 4}}},
        )
        counters.assert_called_once_with(pernic=True)

    @patch("linux_metrics.psutil.net_io_counters", side_effect=OSError("no /proc/net/dev"))
    def test_unreadable_counters_give_none(self, _counters) -> None:
        linux_metrics._warned.clear()
        with redirect_stdout(io.StringIO()):
            result = safe_collect("Network", read_interface_counters, linux_metrics.INTERFACES_UNAVAILABLE)

        self.assertEqual(result, {"interfaces": None})


class TestInterfaceErrorDeltas(unittest.TestCase):
    ETH0_BEFORE = {"eth0": {"errin": 10, "errout": 0, "dropin": 100, "dropout": 5}}

    def test_reports_growth_since_previous_snapshot(self) -> None:
        now = {"eth0": {"errin": 12, "errout": 0, "dropin": 130, "dropout": 5}}

        self.assertEqual(
            interface_error_deltas(now, self.ETH0_BEFORE),
            [{"name": "eth0", "errors_in": 2, "errors_out": 0, "drops_in": 30, "drops_out": 0}],
        )

    def test_first_snapshot_lists_interfaces_with_unknown_counts(self) -> None:
        self.assertEqual(
            interface_error_deltas(self.ETH0_BEFORE, None),
            [{"name": "eth0", "errors_in": None, "errors_out": None, "drops_in": None, "drops_out": None}],
        )

    def test_new_interface_has_unknown_counts(self) -> None:
        now = {**self.ETH0_BEFORE, "wlan0": {"errin": 0, "errout": 0, "dropin": 0, "dropout": 0}}

        deltas = {d["name"]: d for d in interface_error_deltas(now, self.ETH0_BEFORE)}

        self.assertEqual(deltas["eth0"]["drops_in"], 0)
        self.assertIsNone(deltas["wlan0"]["drops_in"])

    def test_counter_reset_is_unknown(self) -> None:
        now = {"eth0": {"errin": 0, "errout": 0, "dropin": 0, "dropout": 0}}

        self.assertIsNone(interface_error_deltas(now, self.ETH0_BEFORE)[0]["drops_in"])

    def test_unavailable_counters_give_none_and_no_interfaces_give_empty_list(self) -> None:
        self.assertIsNone(interface_error_deltas(None, self.ETH0_BEFORE))
        self.assertEqual(interface_error_deltas({}, None), [])


if __name__ == "__main__":
    unittest.main()


SMALL_SWAP_BYTES = 495_616  # 484 KiB: real swap use seen on a WSL2 machine


class TestSmallSwapUsage(unittest.TestCase):
    """Small non-zero swap use must stay non-zero: rounding to 0.01 GiB used to make it 0."""

    # psutil itself rounds percent to 0.1, so it reports 0.0 here.
    @patch("linux_metrics.psutil.swap_memory", return_value=Swap(2 * GIB, SMALL_SWAP_BYTES, 0, 0.0, 0, 0))
    def test_small_usage_is_sent_unrounded(self, _swap) -> None:
        usage = get_swap_usage()

        self.assertGreater(usage["swap_used_gb"], 0)
        self.assertEqual(usage["swap_used_gb"], SMALL_SWAP_BYTES / 1024**3)
        self.assertGreater(usage["swap_usage_percent"], 0)
        self.assertAlmostEqual(usage["swap_usage_percent"], SMALL_SWAP_BYTES / (2 * GIB) * 100)

    @patch("linux_metrics.psutil.swap_memory", return_value=Swap(2 * GIB, SMALL_SWAP_BYTES, 0, 0.0, 0, 0))
    def test_small_usage_survives_the_json_payload(self, _swap) -> None:
        import json

        from api_client import build_payload

        usage = get_swap_usage()
        sent = json.loads(json.dumps(build_payload({"memory": dict(usage)})))

        self.assertEqual(sent["memory"]["swap_used_gb"], usage["swap_used_gb"])
        self.assertGreater(sent["memory"]["swap_used_gb"], 0)

    @patch("linux_metrics.psutil.swap_memory", return_value=Swap(2 * GIB, 0, 0, 0.0, 0, 0))
    def test_zero_usage_stays_exactly_zero(self, _swap) -> None:
        usage = get_swap_usage()

        self.assertEqual((usage["swap_used_gb"], usage["swap_usage_percent"]), (0.0, 0.0))
