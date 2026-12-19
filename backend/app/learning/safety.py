"""Read-only guarantee for the Linux commands shown in lessons.

Montra never runs these commands: the UI only displays them so a learner can copy them.
Even so, every command must be safe to paste into a shell on a production machine, so each
template is checked when the lesson is loaded (an unsafe lesson fails at import, and in tests):

- only allowlisted programs, each with argument rules (e.g. `cat` may read only /proc and /sys,
  `ethtool` may only show statistics, never change settings);
- no shell features that could write or chain commands: redirection, `;`, `&`, `&&`, `||`,
  command substitution, variables, `sudo`. Pipes are allowed between allowlisted programs;
- placeholders ({device}, {mount}, {interface}) are only valid as whole arguments.

The values that replace placeholders are validated separately (PLACEHOLDER_PATTERNS in
schemas.py) before the UI inserts them.
"""

import re
import shlex
from collections.abc import Callable

PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
# Characters that would let the shell expand, substitute, redirect or chain.
FORBIDDEN_CHARACTERS = set("`$;&<>\\\n\r")
# Shell operators shlex reports as separate tokens; only "|" is allowed.
OPERATORS = {";", "&", "&&", "||", "|&", ">", ">>", "<", "<<", "(", ")", ";;"}


def _anything(args: list[str]) -> str | None:
    return None


def _no_args(args: list[str]) -> str | None:
    return "takes no arguments here" if args else None


def _only(*allowed: str) -> Callable[[list[str]], str | None]:
    def check(args: list[str]) -> str | None:
        extra = [arg for arg in args if arg not in allowed]
        return f"unexpected arguments {extra}" if extra else None

    return check


def _kernel_files(args: list[str]) -> str | None:
    paths = [arg for arg in args if not arg.startswith("-")]
    if not paths:
        return "must name a file"
    outside = [path for path in paths if not path.startswith(("/proc/", "/sys/"))]
    return f"may only read /proc and /sys, not {outside}" if outside else None


def _top(args: list[str]) -> str | None:
    # Interactive top can kill or renice processes with a keypress; batch mode cannot.
    return None if "-b" in args and "-n" in args else "must run in batch mode (-b -n N)"


def _ip(args: list[str]) -> str | None:
    words = [arg for arg in args if not arg.startswith("-")]
    if not words or words[0] not in ("link", "addr", "address") or (len(words) > 1 and words[1] != "show"):
        return "only `ip [-s] link|addr show` is allowed"
    return None


def _ethtool(args: list[str]) -> str | None:
    # Read-only forms: settings (no option), -S statistics, -i driver info, -g ring sizes.
    options = [arg for arg in args if arg.startswith("-")]
    bad = [option for option in options if option not in ("-S", "-i", "-g")]
    if bad:
        return f"ethtool options {bad} are not read-only"
    if len([arg for arg in args if not arg.startswith("-")]) != 1:
        return "must name exactly one interface"
    return None


def _swapon(args: list[str]) -> str | None:
    # Any other swapon use enables swap devices.
    return None if args and all(arg in ("--show", "-s", "--summary") for arg in args) else "only `swapon --show` is allowed"


def _nstat(args: list[str]) -> str | None:
    if "-s" not in args:
        return "must use -s so nstat does not write its history file"
    extra = [arg for arg in args if arg not in ("-a", "-s", "-z")]
    return f"unexpected arguments {extra}" if extra else None


def _du(args: list[str]) -> str | None:
    # -x (also inside combined flags such as -xh) keeps du on one filesystem, so it never
    # wanders into /proc or network mounts.
    one_filesystem = any(
        arg == "--one-file-system" or (arg.startswith("-") and not arg.startswith("--") and "x" in arg)
        for arg in args
    )
    return None if one_filesystem else "must use -x to stay on one filesystem"


# Program -> argument check. Every program here only reads.
ALLOWED_PROGRAMS: dict[str, Callable[[list[str]], str | None]] = {
    # system and CPU
    "uptime": _only("-s", "-p"),
    "pgrep": _anything,  # lists matching processes; pkill (which signals them) is not allowed
    "nproc": _no_args,
    "lscpu": _no_args,
    "top": _top,
    "ps": _anything,
    "vmstat": _anything,
    "mpstat": _anything,  # sysstat
    "pidstat": _anything,  # sysstat
    "iostat": _anything,  # sysstat
    # memory
    "free": _anything,
    "swapon": _swapon,
    # disk
    "df": _anything,
    "du": _du,
    "findmnt": _anything,
    "lsblk": _anything,
    "lsof": _only("+L1"),  # deleted files still held open
    # network
    "ip": _ip,
    "ethtool": _ethtool,
    "ss": _only("-s", "-t", "-i", "-n", "-ti", "-tin", "-tn"),
    # nstat updates a history file unless -s (no update) is given.
    "nstat": _nstat,
    # kernel files and text filters (pipes only)
    "cat": _kernel_files,
    "grep": _anything,
    "head": _anything,
    "tail": _anything,
    "sort": _anything,
}

# Filters read stdin; a pipe may only start with an inspection program.
FILTERS = {"grep", "head", "tail", "sort"}


def command_problems(template: str) -> list[str]:
    """Why a command template is not safe to show, or [] if it is."""
    problems: list[str] = []
    if FORBIDDEN_CHARACTERS & set(template):
        problems.append(f"contains forbidden characters {sorted(FORBIDDEN_CHARACTERS & set(template))}")
        return problems
    for match in PLACEHOLDER.finditer(template):
        before = template[match.start() - 1] if match.start() > 0 else " "
        after = template[match.end()] if match.end() < len(template) else " "
        if before not in " /" or after not in " /":
            problems.append(f"placeholder {match.group(0)} must be a whole argument or path segment")
    if re.search(r"[{}]", PLACEHOLDER.sub("", template)):
        problems.append("contains braces outside a placeholder")

    lexer = shlex.shlex(PLACEHOLDER.sub("PLACEHOLDER", template), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError as error:  # unbalanced quotes
        return [*problems, f"cannot be parsed: {error}"]

    segments: list[list[str]] = [[]]
    for token in tokens:
        if token in OPERATORS:
            problems.append(f"uses the shell operator {token!r}")
        elif token == "|":
            segments.append([])
        else:
            segments[-1].append(token)

    for position, segment in enumerate(segments):
        if not segment:
            problems.append("has an empty pipeline segment")
            continue
        program, *args = segment
        if program == "sudo":
            problems.append("uses sudo (mark the command needs_root instead)")
            continue
        check = ALLOWED_PROGRAMS.get(program)
        if check is None:
            problems.append(f"program {program!r} is not on the read-only allowlist")
            continue
        if position == 0 and program in FILTERS and program != "grep":
            problems.append(f"{program!r} may only be used after a pipe")
        if position > 0 and program not in FILTERS:
            problems.append(f"only text filters may follow a pipe, not {program!r}")
        problem = check(args)
        if problem:
            problems.append(f"{program}: {problem}")
    return problems
