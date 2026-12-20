"""All guidance, indexed by rule, with every reference checked when it is loaded.

A guide that names a lesson, command, term or rule that does not exist fails at import (and so
in the tests) instead of showing a learner a broken step.
"""

from dataclasses import dataclass

from app.guidance.content import cpu, disk, evidence, memory, network
from app.guidance.schemas import CommandRef, FindingGuide, Variant
from app.guidance.selection import select_variant
from app.investigations.rules import ALL_RULES
from app.investigations.schemas import Finding
from app.learning.registry import LESSONS, LessonRegistry

CONTENT_MODULES = (evidence, cpu, memory, disk, network)
# Lessons whose commands are about evidence collection: the only ones an unknown finding may
# send a learner to, because an unknown finding says nothing about the host itself.
EVIDENCE_LESSON_CATEGORIES = {"basics", "evidence"}


@dataclass(frozen=True)
class GuideMatch:
    guide: FindingGuide
    variant: Variant


class GuideRegistry:
    def __init__(self, guides: list[FindingGuide], lessons: LessonRegistry = LESSONS, rule_ids: set[str] | None = None):
        self._lessons = lessons
        self._rule_ids = {rule.rule_id for rule in ALL_RULES} if rule_ids is None else rule_ids
        self._guides: dict[str, list[FindingGuide]] = {}
        for guide in guides:
            self._validate(guide)
            for other in self._guides.get(guide.rule_id, []):
                overlap = set(other.rule_versions) & set(guide.rule_versions)
                if overlap:
                    raise ValueError(f"guide {guide.rule_id}: rule versions {sorted(overlap)} are covered twice")
            self._guides.setdefault(guide.rule_id, []).append(guide)

    def rule_ids(self) -> list[str]:
        return list(self._guides)

    def get(self, rule_id: str, rule_version: int) -> FindingGuide | None:
        return next((guide for guide in self._guides.get(rule_id, []) if rule_version in guide.rule_versions), None)

    def for_finding(self, finding: Finding) -> GuideMatch | None:
        """The guide and variant for a stored finding, or None when there is no guidance for it."""
        guide = self.get(finding.rule_id, finding.rule_version)
        variant = select_variant(guide, finding) if guide else None
        return GuideMatch(guide, variant) if guide and variant else None

    # --- Reference checks ---------------------------------------------------------------

    def _validate(self, guide: FindingGuide) -> None:
        if guide.rule_id not in self._rule_ids:
            raise ValueError(f"guide for unknown rule {guide.rule_id!r}")
        for variant in guide.variants:
            where = f"guide {guide.rule_id}, variant {variant.id}"
            for key in variant.learn.lessons:
                self._lesson(key, where)
            for term in variant.learn.terms:
                if term.term not in {defined.term for defined in self._lesson(term.lesson, where).terms}:
                    raise ValueError(f"{where}: lesson {term.lesson} defines no term {term.term!r}")
            for rule_id in variant.learn.related_findings:
                if rule_id not in self._rule_ids or rule_id == guide.rule_id:
                    raise ValueError(f"{where}: related finding {rule_id!r} is not another rule")
            for step in variant.investigate:
                self._command(step.command, where)
                if "unknown" in variant.when.statuses:
                    category = self._lesson(step.command.lesson, where).category
                    if category not in EVIDENCE_LESSON_CATEGORIES:
                        raise ValueError(
                            f"{where}: an unknown finding's steps must be about evidence collection, "
                            f"not {step.command.lesson} commands"
                        )
            for action in variant.resolve.actions if variant.resolve else []:
                for ref in action.verify_commands:
                    self._command(ref, where)

    def _lesson(self, key: str, where: str):
        lesson = self._lessons.get(key)
        if lesson is None:
            raise ValueError(f"{where}: unknown lesson {key!r}")
        return lesson

    def _command(self, ref: CommandRef, where: str) -> None:
        if ref.command not in {command.id for command in self._lesson(ref.lesson, where).commands}:
            raise ValueError(f"{where}: lesson {ref.lesson} has no command {ref.command!r}")


GUIDES = GuideRegistry([guide for module in CONTENT_MODULES for guide in module.GUIDES])
