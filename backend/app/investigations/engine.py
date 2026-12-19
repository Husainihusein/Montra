"""Investigation engine: runs the rules over an EvidenceBundle and summarises the result.

Pure: no database, no clock. The same evidence always gives the same findings.
"""

import logging

from app.investigations.evidence import EvidenceBundle
from app.investigations.rules import ALL_RULES
from app.investigations.rules.common import RuleSpec, unknown_result, window_ref, worst
from app.investigations.schemas import (
    CATEGORY_ORDER,
    STATUS_ORDER,
    Finding,
    Scope,
    Status,
    StatusCounts,
)

logger = logging.getLogger(__name__)

# Stored with every investigation, together with each finding's rule_version and the limits
# used, so any stored result can be traced to the code that produced it.
#   patch: user-facing wording changed; no status or check outcome can change.
#   minor: a rule's behaviour changed (that rule's version is bumped too), or rules were added.
#   major: findings or investigations changed shape in a way older readers cannot handle.
#
# 1.0.0  Phase 2 rules.
# 1.0.1  Wording only: cpu.load's ok summary counts runnable and blocked tasks; swap-in checks
#        say "at or above" (as computed); the swap size check is labelled swap size.
# 1.1.0  memory.swap v2: missing or sparse swap usage gives unknown instead of ok "Swap unused".
# 1.1.1  Display only: memory.swap shows small swap amounts in MB or KB and keeps 6 decimals
#        of GB in its observations, so small non-zero usage no longer reads as 0.00 GB.
ENGINE_VERSION = "1.1.1"


def select_rules(scope: Scope, rules: tuple[RuleSpec, ...] = ALL_RULES) -> list[RuleSpec]:
    """Rules for a scope. Evidence rules always run: they explain what could be judged."""
    return [rule for rule in rules if scope == "all" or rule.category in ("evidence", scope)]


def _evaluate(rule: RuleSpec, evidence: EvidenceBundle) -> Finding:
    try:
        result = rule.evaluate(evidence)
    except Exception:
        # A bug in one rule must not lose the whole investigation. It is logged in full and
        # reported as unknown, so it is visible and never mistaken for healthy.
        logger.exception("Investigation rule %s failed for host %r", rule.rule_id, evidence.hostname)
        result = unknown_result(
            "Check could not be completed",
            "Montra hit an internal error while evaluating this check, so its result is unknown. "
            "The error has been logged.",
            evidence_refs=[window_ref(evidence)],
        )
    return Finding(
        **result.model_dump(),
        rule_id=rule.rule_id,
        rule_version=rule.version,
        category=rule.category,
        lesson_key=rule.lesson_key,
    )


def sort_findings(findings: list[Finding]) -> list[Finding]:
    """Most severe first; then by category and rule id so the order is always the same."""
    return sorted(
        findings,
        key=lambda f: (STATUS_ORDER.index(f.status), CATEGORY_ORDER.index(f.category), f.rule_id),
    )


def run_rules(
    evidence: EvidenceBundle, scope: Scope = "all", rules: tuple[RuleSpec, ...] = ALL_RULES
) -> list[Finding]:
    return sort_findings([_evaluate(rule, evidence) for rule in select_rules(scope, rules)])


def status_counts(findings: list[Finding]) -> StatusCounts:
    counts = StatusCounts()
    for finding in findings:
        setattr(counts, finding.status, getattr(counts, finding.status) + 1)
    return counts


def overall_status(findings: list[Finding]) -> Status:
    """The host's overall health: the worst status among the health findings.

    - The evidence-coverage finding describes the data, not the host, so it is excluded.
    - Unknown findings never count as healthy: if no health finding could be evaluated, the
      overall status is "unknown". If some are ok and others unknown, the result is "ok",
      and status_counts keeps the unknown count visible alongside it.
    """
    return worst(f.status for f in findings if f.category != "evidence")
