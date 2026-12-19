"""Lesson content: structure, versioning and links to the investigation rules."""

import re

import pytest

from app.investigations.rules import ALL_RULES
from app.learning.registry import LESSONS, LessonRegistry
from app.learning.schemas import PLACEHOLDER_EXAMPLES, Lesson

RULE_LESSON_KEYS = {rule.lesson_key for rule in ALL_RULES}
ALL_LESSONS = LESSONS.ordered()
ALL_COMMANDS = [(lesson.key, command) for lesson in ALL_LESSONS for command in lesson.commands]


def lesson(key: str = "test", version: int = 1, **overrides) -> Lesson:
    values = dict(
        key=key, version=version, title="T", category="cpu", summary="S", visuals=[],
        concept=["c"], why_it_matters=["w"], how_montra_measures=["h"],
    )
    return Lesson(**{**values, **overrides})


# --- Registry ------------------------------------------------------------------------


def test_lessons_are_in_learning_order() -> None:
    categories = [lesson.category for lesson in ALL_LESSONS]

    assert categories[:2] == ["basics", "evidence"]
    assert categories == sorted(categories, key=["basics", "evidence", "cpu", "memory", "disk", "network"].index)


def test_latest_version_is_served_and_older_versions_stay_retrievable() -> None:
    registry = LessonRegistry([lesson("a", 1, title="Old"), lesson("a", 2, title="New")])

    assert registry.get("a").title == "New"
    assert registry.get("a", 1).title == "Old"
    assert registry.get("a", 3) is None
    assert registry.get("missing") is None
    assert [item.version for item in registry.ordered()] == [2]


@pytest.mark.parametrize(
    ("lessons", "message"),
    [
        ([lesson("a"), lesson("a")], "defined twice"),
        ([lesson("a", 1), lesson("a", 3)], "without gaps"),
        ([lesson("a", 2)], "without gaps"),
        ([lesson("a", related=["nope"])], "unknown lessons"),
    ],
)
def test_registry_rejects_inconsistent_content(lessons, message) -> None:
    with pytest.raises(ValueError, match=message):
        LessonRegistry(lessons)


def test_lesson_content_cannot_contain_an_unsafe_command() -> None:
    from app.learning.schemas import Command

    with pytest.raises(ValueError, match="unsafe command"):
        Command(id="x", template="rm -rf /", purpose="p", example_output="o",
                output_fields=[{"field": "f", "meaning": "m"}], look_for=["l"], healthy_looks_like="h")


def test_every_rule_has_a_lesson() -> None:
    missing = sorted(key for key in RULE_LESSON_KEYS if LESSONS.get(key) is None)

    assert missing == []


def test_all_fourteen_lessons_exist() -> None:
    assert LESSONS.keys() == [
        "reading-findings", "evidence-coverage",
        "cpu-utilisation", "load-average", "iowait", "cpu-time-split", "cpu-steal",
        "linux-memory", "swap",
        "disk-space", "inodes", "disk-io", "iowait-and-disk",
        "network-errors",
    ]


# --- Every lesson ----------------------------------------------------------------------


@pytest.mark.parametrize("item", ALL_LESSONS, ids=lambda item: item.key)
def test_rule_lessons_explain_each_status(item) -> None:
    if item.key in RULE_LESSON_KEYS:
        assert item.status_guidance, f"{item.key} is used by a rule but explains no statuses"
        assert item.commands, f"{item.key} is used by a rule but offers no commands"


@pytest.mark.parametrize("item", ALL_LESSONS, ids=lambda item: item.key)
def test_text_has_balanced_code_markup(item) -> None:
    texts = [*item.concept, *item.why_it_matters, *item.how_montra_measures, *item.status_guidance.values()]
    for text in texts:
        assert text.count("`") % 2 == 0, text
        assert "<" not in text, "lesson text is plain prose, not HTML"


@pytest.mark.parametrize(("key", "command"), ALL_COMMANDS, ids=lambda value: getattr(value, "id", value))
def test_commands_are_complete(key, command) -> None:
    assert command.example_output.strip()
    assert all(field.meaning for field in command.output_fields)
    # A command filled in with the example subjects must still be safe.
    filled = command.template
    for kind in command.placeholders:
        filled = filled.replace("{" + kind + "}", PLACEHOLDER_EXAMPLES[kind])
    from app.learning.safety import command_problems

    assert command_problems(filled) == []


def test_command_ids_are_unique_across_lessons() -> None:
    ids = [command.id for _, command in ALL_COMMANDS]

    assert len(ids) == len(set(ids))


MAC = re.compile(r"(?i)\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b")
DOCUMENTATION_MACS = re.compile(r"(?i)^(00:00:5e:00:53:[0-9a-f]{2}|00:00:00:00:00:00|ff:ff:ff:ff:ff:ff)$")
IPV4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")


@pytest.mark.parametrize(("key", "command"), ALL_COMMANDS, ids=lambda value: getattr(value, "id", value))
def test_example_outputs_are_anonymised(key, command) -> None:
    """Examples are written by hand; they must not leak real hardware or network addresses."""
    for mac in MAC.findall(command.example_output):
        assert DOCUMENTATION_MACS.match(mac), f"{command.id}: use a documentation MAC (00:00:5e:00:53:xx), not {mac}"
    for address in IPV4.findall(command.example_output):
        assert address.startswith(("192.0.2.", "198.51.100.", "203.0.113.", "127.")), f"{command.id}: {address}"
