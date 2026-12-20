"""Choosing a finding's guidance variant: pure and deterministic.

Only the stored finding is read (its rule id and version, status and check outcomes), never
other findings or live data, so the same finding always gets the same guidance and the
engine's result is never re-interpreted.
"""

from app.guidance.schemas import CheckOutcome, Condition, FindingGuide, Variant
from app.investigations.schemas import Check, Finding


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
        check_outcome(finding.reasoning, check_id) == outcome for check_id, outcome in condition.checks.items()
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
