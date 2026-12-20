"""The guidance API's response: a finding's guidance with every reference resolved.

Lesson commands and terms are included in full (from the lesson, not copied into guidance
content), so a client renders one response without further requests and cannot show a
command that differs from the lesson's.
"""

from datetime import datetime

from pydantic import BaseModel

from app.guidance.schemas import ActionKind, Hypothesis, Reading
from app.investigations.schemas import Aggregation, Status
from app.learning.schemas import Command, LessonCategory, PlaceholderKind


class LessonLink(BaseModel):
    key: str
    version: int
    title: str
    category: LessonCategory
    summary: str


class MeasuredValue(BaseModel):
    """A confirmed measurement, copied from the finding's own observation."""

    key: str
    metric: str | None
    label: str
    value: float | int | str | None
    unit: str | None
    aggregation: Aggregation


class ResolvedTerm(BaseModel):
    term: str
    definition: str
    lesson: str


class RelatedFinding(BaseModel):
    """Another finding of the same investigation, with its stored status."""

    finding_id: int
    rule_id: str
    title: str
    status: Status


class ResolvedCommand(BaseModel):
    """A read-only lesson command. `values` fills its placeholders with the finding's subject,
    only for values that pass the placeholder patterns; others stay placeholders."""

    lesson: str
    command: Command
    values: dict[PlaceholderKind, str]


class ResolvedStep(BaseModel):
    id: str
    why: str
    command: ResolvedCommand
    readings: list[Reading]


class ResolvedAction(BaseModel):
    id: str
    title: str
    kind: ActionKind
    when: str
    why_it_helps: str
    prerequisites: list[str]
    risks: list[str]
    side_effects: list[str]
    rollback: str | None
    verify_commands: list[ResolvedCommand]
    verify: list[str]
    # Shown as an example only: never copyable, never run, placeholders never filled in.
    example_command: str | None
    # Placeholder in example_command -> what the learner must identify and put there.
    placeholders: dict[str, str]
    needs_root: bool


class ResolvedUnderstand(BaseModel):
    meaning: list[str]
    measured: list[MeasuredValue]


class ResolvedLearn(BaseModel):
    focus: list[str]
    terms: list[ResolvedTerm]
    lessons: list[LessonLink]
    related_findings: list[RelatedFinding]


class ResolvedInterpret(BaseModel):
    hypotheses: list[Hypothesis]
    limitations: list[str]


class ResolvedResolve(BaseModel):
    summary: str
    actions: list[ResolvedAction]


class GuidedStages(BaseModel):
    version: int
    variant: str
    understand: ResolvedUnderstand
    learn: ResolvedLearn
    investigate: list[ResolvedStep]
    interpret: ResolvedInterpret
    resolve: ResolvedResolve | None


class FindingGuidance(BaseModel):
    """Guidance for one stored finding.

    `guidance` is null when no guidance was written for this rule version (e.g. findings from
    an older rule version); `lesson_guidance` then carries the lesson's text for the status,
    which is also null when the lesson has none.
    """

    investigation_id: int
    finding_id: int
    rule_id: str
    rule_version: int
    status: Status
    # The investigated window: commands run today describe the present, not this window.
    window_start: datetime
    window_end: datetime
    current_state_note: str
    lesson: LessonLink | None
    guidance: GuidedStages | None
    lesson_guidance: str | None
