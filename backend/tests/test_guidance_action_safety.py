"""Example commands for actions that change the system: a narrow allowlist, separate from (and
never relaxing) the read-only lesson command rules."""

import pytest

from app.guidance.action_safety import ALLOWED_ACTION_PROGRAMS, action_command_problems
from app.learning.safety import ALLOWED_PROGRAMS, command_problems


def test_lowering_one_process_priority_is_allowed() -> None:
    assert action_command_problems("renice --priority 10 -p {pid}", "runtime") == []
    assert action_command_problems("renice --priority 19 -p {pid}", "runtime") == []


@pytest.mark.parametrize(
    ("template", "reason"),
    [
        ("renice --priority -5 -p {pid}", "raises priority"),
        ("renice --priority 0 -p {pid}", "not a lower priority"),
        ("renice --priority 20 -p {pid}", "outside the nice range"),
        ("renice -n 10 -p {pid}", "relative or absolute depending on POSIXLY_CORRECT"),
        ("renice --priority 10 -u {pid}", "a whole user's processes"),
        ("renice --priority 10 -g {pid}", "a whole process group"),
        ("renice --priority 10 -p 1234", "a literal process instead of the identified one"),
        ("renice --priority 10 -p {pid} {pid}", "more than one process"),
        ("renice --priority 10 -p {device}", "a placeholder that is not a process"),
    ],
)
def test_renice_arguments_are_narrow(template, reason) -> None:
    assert action_command_problems(template, "runtime"), reason


@pytest.mark.parametrize(
    "template",
    [
        "kill {pid}",
        "kill -9 {pid}",
        "pkill python",
        "killall python",
        "systemctl restart nginx",
        "systemctl stop postgresql",
        "service nginx restart",
        "reboot",
        "shutdown -r now",
        "swapoff -a",
        "rm -rf /var/log/old",
        "sysctl -w vm.swappiness=10",
    ],
)
def test_disruptive_and_unlisted_programs_are_refused(template) -> None:
    problems = action_command_problems(template, "runtime")

    assert any("not on the action allowlist" in problem for problem in problems)


@pytest.mark.parametrize(
    "template",
    [
        "sudo renice --priority 10 -p {pid}",
        "renice --priority 10 -p {pid} | head",
        "renice --priority 10 -p {pid}; reboot",
        "renice --priority 10 -p {pid} && reboot",
        "renice --priority 10 -p $(pgrep python)",
        "renice --priority 10 -p {pid} > /tmp/out",
        "renice --priority 10 -p `pgrep python`",
        "renice --priority 10 -p {pid}\nreboot",
        "renice --priority 10 -p '{pid}",
        "renice --priority {10} -p {pid}",
        "",
    ],
)
def test_shell_features_are_refused(template) -> None:
    assert action_command_problems(template, "runtime")


def test_each_program_belongs_to_one_kind_of_change() -> None:
    assert ALLOWED_ACTION_PROGRAMS["renice"].kind == "runtime"
    assert any("runtime change, not a configuration change" in problem
               for problem in action_command_problems("renice --priority 10 -p {pid}", "configuration"))


def test_action_programs_are_not_read_only_programs() -> None:
    """The two allowlists never overlap, so an action cannot pass as a copyable read-only command."""
    assert not set(ALLOWED_ACTION_PROGRAMS) & set(ALLOWED_PROGRAMS)
    assert command_problems("renice --priority 10 -p {pid}")
