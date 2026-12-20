"""Guidance content model.

One FindingGuide per rule (and rule version) holds ordered variants. A variant is chosen
deterministically from the stored finding alone (its status and the outcome of named checks),
so the same finding always gets the same guidance and rules never need to know it exists.

The model keeps three kinds of statement apart, so a hypothesis can never read as a fact:

- measured: observation keys. Their values come from the finding, never from content text,
  so prose contains no numbers that could drift from what Montra measured;
- meaning / interpretation: what the engine's conclusion means, in plain language;
- hypotheses: possible causes, each with ways to confirm it and ways to rule it out.

Text fields are plain prose with `backticks` for inline code, as in lessons. Braces are not
allowed in prose (there is no templating), and every command is a reference to a lesson
command: guidance never contains a read-only command of its own.

Static checks run here, when content is imported. Checks that need other content (lesson,
command and term references, rule ids) run in the registry; checks that need a rule's real
output (the check ids and observation keys a rule emits) run in the tests.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.guidance.action_safety import action_command_problems
from app.investigations.schemas import STATUS_ORDER, Status

# One segment of a check id or observation key that stands for any subject, for rules that
# name checks per subject (interface.eth0.errors -> interface.*.errors). A condition on a
# pattern is met when any matching check has the outcome. A measured pattern shows the subject
# that satisfied the condition's wildcard; with no such wildcard, the rule's first (most severe)
# subject, which carries the finding's status.
WILDCARD = "*"


def reference_problem(reference: str) -> str | None:
    """Why a check id or observation key reference is malformed, or None."""
    parts = reference.split(".")
    if any("*" in part and part != WILDCARD for part in parts):
        return f"{reference!r}: a wildcard must be a whole segment"
    if parts.count(WILDCARD) > 1:
        return f"{reference!r}: at most one wildcard segment"
    if parts and parts[0] == WILDCARD:
        return f"{reference!r}: the first segment must name the subject kind, not a wildcard"
    return None


# Shown with every set of investigation steps: commands report the system now, not the window.
CURRENT_STATE_NOTE = (
    "These commands show the system as it is now. They cannot show what happened during the "
    "investigation window, so their output is not evidence about that window: use it to check "
    "whether the condition is still present."
)

Slug = Annotated[str, Field(pattern=r"^[a-z0-9-]+$", max_length=64)]
# How a check must have turned out: met (passed is true), not_met (false), not_evaluated
# (null: the rule could not evaluate it) or absent (the finding has no check with that id).
CheckOutcome = Literal["met", "not_met", "not_evaluated", "absent"]
# advice: no system change (e.g. reschedule a job). runtime: a temporary change to something
# running, lost when it exits (e.g. renice). configuration: a persistent change. disruptive:
# interrupts work (stopping a process, restarting a service); described in prose only.
ActionKind = Literal["advice", "runtime", "configuration", "disruptive"]


class ContentModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    @model_validator(mode="after")
    def no_templating(self) -> "ContentModel":
        for name, value in self:
            texts = value if isinstance(value, list) else [value]
            for text in texts:
                if isinstance(text, str) and name != "example_command" and ("{" in text or "}" in text):
                    raise ValueError(f"{name}: prose may not contain braces (there is no templating): {text!r}")
        return self


class Condition(ContentModel):
    """When a variant applies. Every part must match."""

    statuses: list[Status] = Field(min_length=1)
    # Check id -> required outcome, e.g. {"cpu_usage.sustained_warning": "not_met"}.
    checks: dict[str, CheckOutcome] = {}

    @field_validator("checks")
    @classmethod
    def well_formed_references(cls, checks: dict[str, CheckOutcome]) -> dict[str, CheckOutcome]:
        for check_id in checks:
            problem = reference_problem(check_id)
            if problem:
                raise ValueError(problem)
        return checks

    @property
    def is_fallback(self) -> bool:
        return not self.checks


class CommandRef(ContentModel):
    """A read-only command from a lesson, by id. Its text and explanation stay in the lesson."""

    lesson: str
    command: str


class TermRef(ContentModel):
    """A term defined in a lesson, by its exact name."""

    lesson: str
    term: str


class Understand(ContentModel):
    """Stage 1: what happened, for someone who has never seen this finding before."""

    # Plain-language meaning of the engine's conclusion. Shown under the engine's own summary.
    meaning: list[str] = Field(min_length=1, max_length=3)
    # Observation keys shown as confirmed measurements, in this order. A key with one `*`
    # segment shows one subject's observation (see WILDCARD).
    measured: list[str] = Field(default=[], max_length=4)

    @field_validator("measured")
    @classmethod
    def well_formed_keys(cls, measured: list[str]) -> list[str]:
        for key in measured:
            problem = reference_problem(key)
            if problem:
                raise ValueError(problem)
        return measured


class Learn(ContentModel):
    """Stage 2: the technical meaning, pointing into lessons instead of repeating them."""

    # Short, finding-specific framing: why these concepts matter for this result.
    focus: list[str] = Field(min_length=1, max_length=3)
    terms: list[TermRef] = Field(default=[], max_length=4)
    # The lesson to read next. Defaults to the rule's own lesson when empty.
    lessons: list[str] = Field(default=[], max_length=3)
    # Other findings in the same investigation that help (the UI shows their live status).
    related_findings: list[str] = Field(default=[], max_length=3)


class Reading(ContentModel):
    """One possible result of a step and what it could mean. Never a conclusion."""

    if_you_see: str
    it_could_mean: str
    next: str | None = None


class Step(ContentModel):
    """Stage 3 and 4: one read-only command to run, why now, and how to read its output."""

    id: Slug
    command: CommandRef
    # Why this command, for this finding, at this point. The lesson explains the command itself.
    why: str
    readings: list[Reading] = Field(min_length=1, max_length=4)


class Hypothesis(ContentModel):
    """A possible cause. It is worded as a possibility and must say how to test it."""

    statement: str
    confirm: list[str] = Field(min_length=1)
    rule_out: list[str] = Field(min_length=1)


class Interpret(ContentModel):
    """Stage 4: possible causes and the limits of what can be concluded."""

    hypotheses: list[Hypothesis] = Field(default=[], max_length=4)
    limitations: list[str] = []


class Action(ContentModel):
    """Stage 5: one conditional remedy, with its risks laid out before anything else."""

    id: Slug
    title: str = Field(max_length=120)
    kind: ActionKind
    # The situation it is for. Required: an action is never presented as the fix for a metric.
    when: str
    why_it_helps: str
    prerequisites: list[str] = []
    risks: list[str] = []
    side_effects: list[str] = []
    rollback: str | None = None
    # How to tell whether it worked: read-only lesson commands and/or prose.
    verify_commands: list[CommandRef] = []
    verify: list[str] = []
    # Runtime and configuration changes only: an example, displayed without a copy button.
    example_command: str | None = None
    needs_root: bool = False

    @model_validator(mode="after")
    def matches_its_kind(self) -> "Action":
        if not self.verify and not self.verify_commands:
            raise ValueError(f"action {self.id}: must say how to verify it")
        if self.kind == "advice":
            if self.example_command is not None:
                raise ValueError(f"action {self.id}: advice has no command")
            return self
        if not self.prerequisites or not self.risks or not self.side_effects:
            raise ValueError(f"action {self.id}: a {self.kind} action needs prerequisites, risks and side effects")
        if self.kind == "disruptive":
            if self.example_command is not None:
                raise ValueError(f"action {self.id}: disruptive actions are described in prose only, never as a command")
            return self
        if self.example_command is None or self.rollback is None:
            raise ValueError(f"action {self.id}: a {self.kind} action needs an example command and a rollback")
        problems = action_command_problems(self.example_command, self.kind)
        if problems:
            raise ValueError(f"action {self.id}: unsafe example command {self.example_command!r}: {'; '.join(problems)}")
        return self


class Resolve(ContentModel):
    """Stage 5. `summary` sets expectations before any action (e.g. "usually nothing to fix")."""

    summary: str
    actions: list[Action] = Field(default=[], max_length=4)


class Variant(ContentModel):
    """Guidance for one situation a rule can report."""

    id: Slug
    when: Condition
    understand: Understand
    learn: Learn
    investigate: list[Step] = Field(default=[], max_length=5)
    interpret: Interpret = Interpret()
    resolve: Resolve | None = None

    @model_validator(mode="after")
    def fits_its_statuses(self) -> "Variant":
        statuses = set(self.when.statuses)
        if "unknown" in statuses and len(statuses) > 1:
            raise ValueError(f"variant {self.id}: unknown is about missing evidence and needs its own variant")
        if "unknown" in statuses:
            # Unknown is never a confirmed problem with the host: no measurements to show, and
            # the only remedies are about getting the evidence back.
            if self.understand.measured:
                raise ValueError(f"variant {self.id}: an unknown finding has no measurements to present")
            if self.resolve and any(action.kind != "advice" for action in self.resolve.actions):
                raise ValueError(f"variant {self.id}: unknown findings only get advice about restoring evidence")
        if statuses & {"warning", "critical"} and not self.understand.measured:
            raise ValueError(f"variant {self.id}: a problem finding must show what was measured")
        if statuses & {"warning", "critical"} and (self.resolve is None or not self.resolve.actions):
            raise ValueError(f"variant {self.id}: warning and critical findings need at least one action")
        if "ok" in statuses and self.resolve is not None and self.resolve.actions:
            raise ValueError(f"variant {self.id}: an ok finding needs no remedy")
        if statuses & {"info", "ok"} and self.resolve and any(action.kind != "advice" for action in self.resolve.actions):
            raise ValueError(f"variant {self.id}: info and ok findings only get advice")
        step_ids = [step.id for step in self.investigate]
        if len(step_ids) != len(set(step_ids)):
            raise ValueError(f"variant {self.id}: duplicate step ids")
        if self.resolve:
            action_ids = [action.id for action in self.resolve.actions]
            if len(action_ids) != len(set(action_ids)):
                raise ValueError(f"variant {self.id}: duplicate action ids")
        return self


class FindingGuide(ContentModel):
    """All guidance for one rule. Variants are tried in order; the first match wins."""

    rule_id: str
    # The rule versions this content was written for. Findings from other versions get the
    # lesson's status guidance instead, so text is never applied to logic it does not describe.
    rule_versions: list[int] = Field(min_length=1)
    # Bump when the guidance changes meaning; reported with every resolved guide. This marks
    # a revision, not stored history: only the current text is kept, and every finding is
    # resolved against it when read. (Lessons differ: their old versions stay servable.)
    version: int = Field(ge=1)
    # The statuses this guide covers, each with a fallback variant (no check conditions).
    # Usually every status the rule can report; a guide may cover fewer while its content is
    # written in batches, and findings with any other status get the lesson's guidance.
    statuses: list[Status] = Field(min_length=1)
    variants: list[Variant] = Field(min_length=1)

    @field_validator("statuses")
    @classmethod
    def in_status_order(cls, statuses: list[Status]) -> list[Status]:
        return sorted(set(statuses), key=STATUS_ORDER.index)

    @model_validator(mode="after")
    def every_status_covered_and_every_variant_reachable(self) -> "FindingGuide":
        ids = [variant.id for variant in self.variants]
        if len(ids) != len(set(ids)):
            raise ValueError(f"guide {self.rule_id}: duplicate variant ids")
        covered: set[Status] = set()
        for variant in self.variants:
            statuses = set(variant.when.statuses)
            if statuses - set(self.statuses):
                raise ValueError(f"guide {self.rule_id}: variant {variant.id} names statuses the rule does not report")
            if statuses <= covered:
                raise ValueError(f"guide {self.rule_id}: variant {variant.id} can never be chosen (an earlier fallback covers it)")
            if variant.when.is_fallback:
                covered |= statuses
        missing = [status for status in self.statuses if status not in covered]
        if missing:
            raise ValueError(f"guide {self.rule_id}: no fallback variant for {missing}")
        return self
