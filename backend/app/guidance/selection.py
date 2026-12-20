"""Choosing a finding's guidance variant: pure and deterministic.

Only the stored finding is read (its rule id and version, status and check outcomes), never
other findings or live data, so the same finding always gets the same guidance and the
engine's result is never re-interpreted.

Rules that judge several subjects name their checks and observations per subject, such as
`interface.eth0.errors`. Content refers to them with one `*` segment (`interface.*.errors`):
a condition on a pattern is met when any matching check has the required outcome.
"""

import re

from app.guidance.schemas import WILDCARD, CheckOutcome, Condition, FindingGuide, Variant
from app.investigations.schemas import Check, Finding


def key_matches(pattern: str, key: str) -> bool:
    """Whether a check id or observation key matches a reference that may hold one `*` segment."""
    if WILDCARD not in pattern.split("."):
        return pattern == key
    expression = r"\.".join("[^.]+" if part == WILDCARD else re.escape(part) for part in pattern.split("."))
    return re.fullmatch(expression, key) is not None


def outcomes(reasoning: list[Check], check_id: str) -> set[CheckOutcome]:
    """Every outcome of the checks a reference names: one for a plain id, any number for a pattern."""
    found = {
        "not_evaluated" if check.passed is None else "met" if check.passed else "not_met"
        for check in reasoning
        if key_matches(check_id, check.id)
    }
    return found or {"absent"}


def subject_prefix(pattern: str) -> str | None:
    """The segments before a reference's wildcard (`interface` in `interface.*.errors`), or None."""
    parts = pattern.split(".")
    return ".".join(parts[: parts.index(WILDCARD)]) if WILDCARD in parts else None


def matched_subjects(condition: Condition, reasoning: list[Check]) -> dict[str, str]:
    """Which subject satisfied each wildcard in a condition, keyed by the subject prefix.

    For `interface.*.errors: not_met` this is the first interface, in the finding's order, whose
    errors check is not met. The rule lists subjects from most to least severe, so it is the most
    severe subject that made the condition true. Measured values then show that subject, never
    one that played no part in choosing the variant. `absent` binds nothing.
    """
    subjects: dict[str, str] = {}
    for pattern, outcome in condition.checks.items():
        prefix = subject_prefix(pattern)
        if prefix is None or outcome == "absent" or prefix in subjects:
            continue
        position = pattern.split(".").index(WILDCARD)
        for check in reasoning:
            if key_matches(pattern, check.id) and outcomes([check], check.id) == {outcome}:
                subjects[prefix] = check.id.split(".")[position]
                break
    return subjects


def check_outcome(reasoning: list[Check], check_id: str) -> CheckOutcome:
    """How a check turned out in a finding's reasoning."""
    for check in reasoning:
        if check.id == check_id:
            if check.passed is None:
                return "not_evaluated"
            return "met" if check.passed else "not_met"
    return "absent"


def matches(condition: Condition, finding: Finding) -> bool:
    return finding.status in condition.statuses and all(
        outcome in outcomes(finding.reasoning, check_id) for check_id, outcome in condition.checks.items()
    )


def select_variant(guide: FindingGuide, finding: Finding) -> Variant | None:
    """The first matching variant, or None when the guide does not apply to this finding.

    A guide applies only to its rule and the rule versions it was written for. Within those,
    every status the guide declares has a fallback variant, so a variant is always found; a
    status the guide does not declare (a rule change the content has not caught up with)
    returns None rather than the wrong text.
    """
    if finding.rule_id != guide.rule_id or finding.rule_version not in guide.rule_versions:
        return None
    return next((variant for variant in guide.variants if matches(variant.when, finding)), None)
