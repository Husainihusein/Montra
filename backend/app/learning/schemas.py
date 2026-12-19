"""Lesson content model.

Lessons are written as Python objects (content/*.py) and validated when imported, so a
malformed lesson or an unsafe command fails the test suite instead of reaching a learner.

Text fields are plain prose. The only markup is `backticks` for inline code, which the UI
renders as code; there is no Markdown, so content can never inject HTML.
"""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from app.investigations.schemas import Status
from app.learning.safety import PLACEHOLDER, command_problems

LessonCategory = Literal["basics", "evidence", "cpu", "memory", "disk", "network"]
LESSON_CATEGORY_ORDER: tuple[LessonCategory, ...] = ("basics", "evidence", "cpu", "memory", "disk", "network")

# Values that may replace a placeholder in a command, e.g. the device "sdd" from a finding's
# evidence reference. The UI checks a value against its pattern before inserting it and shows
# the placeholder unchanged if it does not match, so no shell syntax can ever reach a command
# a learner copies. The patterns are deliberately narrower than what Linux allows (no spaces,
# quotes or shell characters); an unusual name just stays a placeholder.
PlaceholderKind = Literal["device", "mount", "interface"]
PLACEHOLDER_PATTERNS: dict[PlaceholderKind, str] = {
    # Kernel block device names: sda, nvme0n1, nvme0n1p2, dm-0, md127, mmcblk0p1, vda, xvda.
    "device": r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$",
    # Absolute mount paths made of safe characters: /, /var, /srv/data_1. No "." or ".."
    # segments, so a value can never climb out of the path it names.
    "mount": r"^/(?:(?!\.\.?(?:/|$))[A-Za-z0-9_.-]+(?:/(?!\.\.?(?:/|$))[A-Za-z0-9_.-]+)*)?$",
    # Interface names: at most 15 characters (IFNAMSIZ - 1): eth0, ens3, wlp2s0, br-1a2b3c, bond0.100.
    "interface": r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,14}$",
}
# Shown in place of a placeholder when the finding names no subject (or an unsafe one).
PLACEHOLDER_EXAMPLES: dict[PlaceholderKind, str] = {"device": "sda", "mount": "/", "interface": "eth0"}

# Frontend-native visuals a lesson can show (components/visuals/registry.ts in the frontend).
VisualKey = Literal[
    "sample-strip",  # real samples against a threshold: what "sustained" and p95 mean
    "coverage-strip",  # real samples and gaps across the window
    "cpu-timeline",  # illustration: one CPU switching between running, idle and iowait
    "run-queue",  # illustration: runnable vs uninterruptible (D state) tasks and load
    "load-decay",  # illustration: how the 1/5/15-minute averages follow a burst
    "cpu-time-split",  # real user / system / iowait / steal over the window
    "steal-slices",  # illustration: a hypervisor sharing physical CPUs between VMs
    "memory-composition",  # illustration (simplified model): applications, cache, free, swap
    "swap-flow",  # illustration: pages moving between RAM and swap
    "io-path",  # illustration: a read from application to device
    "io-queue",  # illustration (simplified model): a request queue filling up
    "correlation-scatter",  # real iowait vs disk IOPS pairs
    "packet-path",  # illustration: where errors and drops happen on receive
]

# Where a note applies. "linux" is standard behaviour on physical or typical cloud hosts.
Environment = Literal["linux", "wsl2", "virtual-machine", "container"]


class ContentModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class EnvironmentNote(ContentModel):
    environment: Environment
    note: str


class Term(ContentModel):
    term: str
    definition: str


class OutputField(ContentModel):
    """One column or field in a command's output."""

    field: str
    meaning: str
    look_for: str | None = None


class Command(ContentModel):
    """A read-only Linux command a learner can run to investigate for themselves."""

    id: str = Field(pattern=r"^[a-z0-9-]+$")
    # The command, with {device}, {mount} or {interface} where a finding's subject goes.
    template: str
    purpose: str
    # Package that provides it when it is not installed by default (Debian/Ubuntu name).
    package: str | None = None
    needs_root: bool = False
    # Written by hand to illustrate a typical result (shown labelled "Example output").
    example_output: str
    output_fields: list[OutputField] = Field(min_length=1)
    look_for: list[str] = Field(min_length=1)
    healthy_looks_like: str
    environment_notes: list[EnvironmentNote] = []

    @computed_field
    @property
    def placeholders(self) -> list[PlaceholderKind]:
        """Placeholders in the template, in order of first appearance."""
        seen: list[PlaceholderKind] = []
        for name in PLACEHOLDER.findall(self.template):
            if name not in seen:
                seen.append(name)
        return seen

    @field_validator("template")
    @classmethod
    def read_only(cls, template: str) -> str:
        problems = command_problems(template)
        if problems:
            raise ValueError(f"unsafe command {template!r}: {'; '.join(problems)}")
        unknown = set(PLACEHOLDER.findall(template)) - set(PLACEHOLDER_PATTERNS)
        if unknown:
            raise ValueError(f"unknown placeholders {sorted(unknown)} in {template!r}")
        return template


class LessonSummary(ContentModel):
    key: str
    version: int
    title: str
    category: LessonCategory
    summary: str
    visuals: list[VisualKey]


class Lesson(LessonSummary):
    """Everything needed to understand one kind of finding.

    Versioning: when a lesson's meaning changes, add a new Lesson with the same key and
    version + 1 and keep the old one in the content module. The latest version is served by
    default; older versions stay retrievable (?version=N), so an explanation can later be
    grounded in exactly the lesson text that was current at the time.
    """

    key: str = Field(pattern=r"^[a-z0-9-]+$", max_length=64)
    version: int = Field(ge=1)
    # What the concept is, in plain language.
    concept: list[str] = Field(min_length=1)
    # Why a learner should care: the effect on the system and its users.
    why_it_matters: list[str] = Field(min_length=1)
    # Where Montra's numbers come from (/proc files, psutil) and how the rule judges them.
    how_montra_measures: list[str] = Field(min_length=1)
    # What a finding with each status means. Rule lessons always explain "unknown".
    status_guidance: dict[Status, str] = {}
    commands: list[Command] = []
    terms: list[Term] = []
    environment_notes: list[EnvironmentNote] = []
    related: list[str] = []

    @model_validator(mode="after")
    def unique_command_ids(self) -> "Lesson":
        ids = [command.id for command in self.commands]
        if len(ids) != len(set(ids)):
            raise ValueError(f"lesson {self.key}: duplicate command ids")
        return self

    def to_summary(self) -> LessonSummary:
        return LessonSummary(**{field: getattr(self, field) for field in LessonSummary.model_fields})


def placeholder_value_is_safe(kind: PlaceholderKind, value: str) -> bool:
    """Whether a value may replace a placeholder (mirrors the frontend check)."""
    return re.fullmatch(PLACEHOLDER_PATTERNS[kind], value) is not None
