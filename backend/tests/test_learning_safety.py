"""Every command shown in a lesson must be read-only (Montra never runs them; learners copy them)."""

import pytest

from app.learning.safety import command_problems
from app.learning.schemas import PLACEHOLDER_EXAMPLES, PLACEHOLDER_PATTERNS, placeholder_value_is_safe


@pytest.mark.parametrize(
    "template",
    [
        "vmstat 1 5",
        "uptime -s",
        "top -b -n 1 | head -15",
        "cat /proc/loadavg",
        "cat /proc/pressure/cpu /proc/pressure/memory",
        "grep -E '^(pswpin|pswpout)' /proc/vmstat",
        "ps -eo stat,pid,comm | grep '^D'",
        "iostat -x 1 3 {device}",
        "cat /sys/block/{device}/queue/rotational",
        "df -h {mount}",
        "du -xh -d 1 /var | sort -h | tail -5",
        "ip -s link show {interface}",
        "ethtool -S {interface}",
        "swapon --show",
        "nstat -a -s -z | grep -E 'TcpRetransSegs|UdpRcvbufErrors'",
        "lsof +L1",
    ],
)
def test_read_only_commands_are_allowed(template) -> None:
    assert command_problems(template) == []


@pytest.mark.parametrize(
    ("template", "problem"),
    [
        ("vmstat 1 5 > /tmp/out", "forbidden characters"),
        ("cat /proc/loadavg; rm -rf /", "forbidden characters"),
        ("vmstat && reboot", "forbidden characters"),
        ("cat /proc/$(whoami)", "forbidden characters"),
        ("cat /proc/`id`", "forbidden characters"),
        ("vmstat || true", "operator"),
        ("sudo vmstat", "sudo"),
        ("rm -rf /", "not on the read-only allowlist"),
        ("kill -9 1", "not on the read-only allowlist"),
        ("pkill python", "not on the read-only allowlist"),
        ("sysctl vm.swappiness", "not on the read-only allowlist"),
        ("tee /etc/passwd", "not on the read-only allowlist"),
        ("top", "batch mode"),
        ("cat /etc/shadow", "may only read /proc and /sys"),
        ("ip link set eth0 down", "only `ip"),
        ("ethtool -s eth0 speed 10", "not read-only"),
        ("ethtool -K eth0 tso off", "not read-only"),
        ("swapon /dev/sdb", "only `swapon --show`"),
        ("du -h /", "must use -x"),
        ("nstat -az", "history file"),
        ("du --max-depth=1 /", "must use -x"),
        ("vmstat | vmstat", "only text filters may follow a pipe"),
        ("head -5 /proc/meminfo", "only be used after a pipe"),
        ("df -h x{mount}", "whole argument"),
        ("df -h {mount", "braces"),
        ("grep 'unterminated", "cannot be parsed"),
    ],
)
def test_unsafe_commands_are_rejected(template, problem) -> None:
    problems = command_problems(template)

    assert any(problem in text for text in problems), problems


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        ("device", "sda"), ("device", "nvme0n1p2"), ("device", "dm-0"), ("device", "mmcblk0p1"),
        ("mount", "/"), ("mount", "/var"), ("mount", "/srv/data_1"), ("mount", "/mnt/.hidden"),
        ("interface", "eth0"), ("interface", "wlp2s0"), ("interface", "br-1a2b3c4d5e6f"), ("interface", "bond0.100"),
    ],
)
def test_real_subject_names_are_accepted(kind, value) -> None:
    assert placeholder_value_is_safe(kind, value)


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        ("device", "sda; rm -rf /"), ("device", "$(reboot)"), ("device", "../../etc"), ("device", "-rf"),
        ("device", ""), ("mount", "var"), ("mount", "/mnt/my disk"), ("mount", "/a/../../etc"),
        ("mount", "//x"), ("mount", "/x`id`"), ("mount", "/var/./log"), ("mount", "/.."), ("interface", "eth0|reboot"), ("interface", "x" * 16),
        ("interface", "-eth0"), ("interface", "eth0\n"),
    ],
)
def test_unsafe_subject_names_are_rejected(kind, value) -> None:
    assert not placeholder_value_is_safe(kind, value)


def test_examples_satisfy_their_own_patterns() -> None:
    assert set(PLACEHOLDER_EXAMPLES) == set(PLACEHOLDER_PATTERNS)
    for kind, example in PLACEHOLDER_EXAMPLES.items():
        assert placeholder_value_is_safe(kind, example)
