"""Resolving a stored finding's guidance: pure and deterministic.

Input is the stored finding, its investigation's window and sibling findings; output depends
on nothing else (no clock, no live data, no database), so the same finding always resolves to
the same guidance, and nothing is written.
"""

from datetime import datetime

from app.guidance.action_safety import ACTION_PLACEHOLDERS
from app.guidance.registry import GUIDES, GuideRegistry
from app.guidance.responses import (
    FindingGuidance,
    GuidedStages,
    LessonLink,
    MeasuredValue,
    RelatedFinding,
    ResolvedAction,
    ResolvedCommand,
    ResolvedInterpret,
    ResolvedLearn,
    ResolvedResolve,
    ResolvedStep,
    ResolvedTerm,
    ResolvedUnderstand,
)
from app.guidance.schemas import CURRENT_STATE_NOTE, WILDCARD, CommandRef, FindingGuide, Variant
from app.guidance.selection import key_matches, matched_subjects, subject_prefix
from app.investigations.schemas import EvidenceRef, Observation, StoredFinding
from app.learning.registry import LESSONS, LessonRegistry
from app.learning.safety import PLACEHOLDER
from app.learning.schemas import Lesson, PlaceholderKind, placeholder_value_is_safe


def lesson_link(lesson: Lesson) -> LessonLink:
    return LessonLink(key=lesson.key, version=lesson.version, title=lesson.title, category=lesson.category, summary=lesson.summary)


def placeholder_values(refs: list[EvidenceRef]) -> dict[PlaceholderKind, str]:
    """The finding's subject for each placeholder kind, when it names exactly one safe value.

    A finding about several interfaces (or none) leaves {interface} as a placeholder rather
    than guessing which one a command should inspect.
    """
    candidates: dict[PlaceholderKind, set[str]] = {"device": set(), "mount": set(), "interface": set()}
    for ref in refs:
        if ref.kind == "device" and ref.name:
            candidates["device"].add(ref.name)
        if ref.kind == "device" and ref.path:
            candidates["mount"].add(ref.path)
        if ref.kind == "interface" and ref.name:
            candidates["interface"].add(ref.name)
    return {
        kind: next(iter(values))
        for kind, values in candidates.items()
        if len(values) == 1 and placeholder_value_is_safe(kind, next(iter(values)))
    }


def measured_observation(observations: list[Observation], key: str, subjects: dict[str, str]) -> Observation | None:
    """The observation a measured key names.

    A key with a `*` segment shows the subject that satisfied the variant's condition, when the
    condition had a wildcard for the same kind of subject; if that subject has no such
    observation, nothing is shown rather than another subject's value. Otherwise it shows the
    first match in the finding's order: the most severe subject, which carries the finding's
    own status and is the one its title names.
    """
    prefix = subject_prefix(key)
    if prefix is not None and prefix in subjects:
        key = key.replace(WILDCARD, subjects[prefix], 1)
        return next((observation for observation in observations if observation.key == key), None)
    return next((observation for observation in observations if key_matches(key, observation.key)), None)


class GuidanceResolver:
    def __init__(self, guides: GuideRegistry = GUIDES, lessons: LessonRegistry = LESSONS):
        self._guides = guides
        self._lessons = lessons

    def resolve(
        self,
        investigation_id: int,
        window_start: datetime,
        window_end: datetime,
        finding: StoredFinding,
        findings: list[StoredFinding],
    ) -> FindingGuidance:
        lesson = self._lessons.get(finding.lesson_key)
        match = self._guides.for_finding(finding)
        guidance = self._stages(match.guide, match.variant, finding, findings) if match else None
        return FindingGuidance(
            investigation_id=investigation_id,
            finding_id=finding.id,
            rule_id=finding.rule_id,
            rule_version=finding.rule_version,
            status=finding.status,
            window_start=window_start,
            window_end=window_end,
            current_state_note=CURRENT_STATE_NOTE,
            lesson=lesson_link(lesson) if lesson else None,
            guidance=guidance,
            lesson_guidance=None if guidance or lesson is None else lesson.status_guidance.get(finding.status),
        )

    def _stages(self, guide: FindingGuide, variant: Variant, finding: StoredFinding, findings: list[StoredFinding]) -> GuidedStages:
        values = placeholder_values(finding.evidence_refs)
        subjects = matched_subjects(variant.when, finding.reasoning)
        by_rule = {other.rule_id: other for other in findings}
        lesson_keys = variant.learn.lessons or [finding.lesson_key]
        return GuidedStages(
            version=guide.version,
            variant=variant.id,
            understand=ResolvedUnderstand(
                meaning=variant.understand.meaning,
                # A key missing from an older stored finding is left out, never shown as a value.
                measured=[
                    MeasuredValue(**observation.model_dump(include=set(MeasuredValue.model_fields)))
                    for key in variant.understand.measured
                    if (observation := measured_observation(finding.observations, key, subjects)) is not None
                ],
            ),
            learn=ResolvedLearn(
                focus=variant.learn.focus,
                terms=[
                    ResolvedTerm(term=ref.term, definition=self._term(ref.lesson, ref.term), lesson=ref.lesson)
                    for ref in variant.learn.terms
                ],
                lessons=[lesson_link(self._lessons.get(key)) for key in lesson_keys],
                # Only findings this investigation has (a scoped investigation has fewer).
                related_findings=[
                    RelatedFinding(finding_id=other.id, rule_id=other.rule_id, title=other.title, status=other.status)
                    for rule_id in variant.learn.related_findings
                    if (other := by_rule.get(rule_id))
                ],
            ),
            investigate=[
                ResolvedStep(id=step.id, why=step.why, command=self._command(step.command, values), readings=step.readings)
                for step in variant.investigate
            ],
            interpret=ResolvedInterpret(hypotheses=variant.interpret.hypotheses, limitations=variant.interpret.limitations),
            resolve=None if variant.resolve is None else ResolvedResolve(
                summary=variant.resolve.summary,
                actions=[
                    ResolvedAction(
                        **action.model_dump(exclude={"verify_commands"}),
                        verify_commands=[self._command(ref, values) for ref in action.verify_commands],
                        placeholders={
                            name: ACTION_PLACEHOLDERS[name]
                            for name in PLACEHOLDER.findall(action.example_command or "")
                        },
                    )
                    for action in variant.resolve.actions
                ],
            ),
        )

    def _command(self, ref: CommandRef, values: dict[PlaceholderKind, str]) -> ResolvedCommand:
        command = next(command for command in self._lessons.get(ref.lesson).commands if command.id == ref.command)
        return ResolvedCommand(
            lesson=ref.lesson,
            command=command,
            values={kind: value for kind, value in values.items() if kind in command.placeholders},
        )

    def _term(self, lesson_key: str, term: str) -> str:
        return next(defined.definition for defined in self._lessons.get(lesson_key).terms if defined.term == term)


RESOLVER = GuidanceResolver()
