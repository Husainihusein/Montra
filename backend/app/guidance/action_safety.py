"""Rules for the example commands shown with actions that change the system.

Two kinds of action may show an example command, and each allowed program belongs to exactly
one of them, so an action cannot be labelled less disruptive than it is:

- runtime: adjusts something already running (e.g. a process's scheduling priority). It takes
  effect at once and is lost when that process exits; nothing is written to configuration;
- configuration: a persistent change that survives a restart. No program is allowed for it
  yet; one is added, with its own narrow rule, when guidance first needs it.

These commands change the system, so they are held to a stricter standard than the read-only
lesson commands (app/learning/safety.py, which this module does not change or relax). Montra
never runs them:

- the UI shows them as examples only, with no copy button, next to their purpose,
  prerequisites, risks, side effects, rollback and verification;
- each is one program on a short allowlist, with exact argument rules. No pipes, no chaining,
  no redirection, no substitution, no `sudo` (an action is marked needs_root instead);
- placeholders name something the learner must identify first ({pid}). They are never filled
  in from a finding, so an example is never a ready-to-run command for a specific process.

Disruptive actions (stopping or killing a process, restarting a service, rebooting, turning
off swap, deleting files) never have a command at all: they are described in prose only.
Their programs are not on this allowlist, so a disruptive command cannot pass by mistake.
"""

import re
import shlex
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from app.learning.safety import FORBIDDEN_CHARACTERS, OPERATORS, PLACEHOLDER

# Placeholder -> what the learner must put there, shown beside the example.
ACTION_PLACEHOLDERS: dict[str, str] = {
    "pid": "the process ID you identified in the investigation steps",
}
PLACEHOLDER_TOKEN = "PLACEHOLDER_{}"

CommandKind = Literal["runtime", "configuration"]


def _renice(args: list[str]) -> str | None:
    # Only lowering one identified process's priority to a fixed nice value. --priority sets an
    # absolute value on every util-linux version (-n is relative under POSIXLY_CORRECT, so its
    # meaning depends on the environment). Negative values raise priority and need root; group
    # (-g) and user (-u) forms would change many processes at once.
    if len(args) != 4 or args[0] != "--priority" or args[2] != "-p" or args[3] != PLACEHOLDER_TOKEN.format("pid"):
        return "only `renice --priority N -p {pid}` is allowed"
    if not re.fullmatch(r"[0-9]{1,2}", args[1]) or not 1 <= int(args[1]) <= 19:
        return "the priority must be a nice value from 1 to 19 (lower priority only)"
    return None


@dataclass(frozen=True)
class ActionProgram:
    kind: CommandKind
    check: Callable[[list[str]], str | None]


# Program -> its kind and argument check. Add a program only with a rule as narrow as the use needs.
ALLOWED_ACTION_PROGRAMS: dict[str, ActionProgram] = {
    # Changes a running process's priority until it exits; no configuration file is touched.
    "renice": ActionProgram("runtime", _renice),
}


def action_command_problems(template: str, kind: CommandKind) -> list[str]:
    """Why an action's example command is not allowed for an action of this kind, or [] if it is."""
    if FORBIDDEN_CHARACTERS & set(template):
        return [f"contains forbidden characters {sorted(FORBIDDEN_CHARACTERS & set(template))}"]
    problems: list[str] = []
    unknown = sorted(set(PLACEHOLDER.findall(template)) - set(ACTION_PLACEHOLDERS))
    if unknown:
        problems.append(f"unknown placeholders {unknown}")
    stripped = PLACEHOLDER.sub(lambda match: PLACEHOLDER_TOKEN.format(match.group(1)), template)
    if re.search(r"[{}]", stripped):
        problems.append("contains braces outside a placeholder")
    if "|" in template:
        problems.append("may not use a pipe")

    lexer = shlex.shlex(stripped, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError as error:  # unbalanced quotes
        return [*problems, f"cannot be parsed: {error}"]
    operators = [token for token in tokens if token in OPERATORS or token == "|"]
    if operators:
        problems.append(f"uses shell operators {operators}")
        return problems
    if not tokens:
        return [*problems, "is empty"]

    program, *args = tokens
    if program == "sudo":
        return [*problems, "uses sudo (mark the action needs_root instead)"]
    allowed = ALLOWED_ACTION_PROGRAMS.get(program)
    if allowed is None:
        return [*problems, f"program {program!r} is not on the action allowlist"]
    if allowed.kind != kind:
        problems.append(f"{program} is a {allowed.kind} change, not a {kind} change")
    problem = allowed.check(args)
    if problem:
        problems.append(f"{program}: {problem}")
    return problems
