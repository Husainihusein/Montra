"""All lessons, every version, indexed by key."""

from app.learning.content import basics, cpu, disk, evidence, memory, network
from app.learning.schemas import LESSON_CATEGORY_ORDER, Lesson

CONTENT_MODULES = (basics, evidence, cpu, memory, disk, network)


class LessonRegistry:
    def __init__(self, lessons: list[Lesson]):
        self._versions: dict[str, dict[int, Lesson]] = {}
        order: list[str] = []
        for lesson in lessons:
            versions = self._versions.setdefault(lesson.key, {})
            if lesson.version in versions:
                raise ValueError(f"lesson {lesson.key} version {lesson.version} is defined twice")
            versions[lesson.version] = lesson
            if lesson.key not in order:
                order.append(lesson.key)
        for key, versions in self._versions.items():
            if sorted(versions) != list(range(1, len(versions) + 1)):
                raise ValueError(f"lesson {key}: versions must be 1..N without gaps, got {sorted(versions)}")
        for lesson in self.latest():
            missing = [key for key in lesson.related if key not in self._versions]
            if missing:
                raise ValueError(f"lesson {lesson.key} relates to unknown lessons {missing}")
        self._order = sorted(order, key=lambda key: LESSON_CATEGORY_ORDER.index(self.get(key).category))

    def keys(self) -> list[str]:
        return list(self._order)

    def latest(self) -> list[Lesson]:
        return [versions[max(versions)] for versions in self._versions.values()]

    def ordered(self) -> list[Lesson]:
        """Latest version of each lesson, in learning order: basics, evidence, CPU … network."""
        return [self.get(key) for key in self._order]

    def get(self, key: str, version: int | None = None) -> Lesson | None:
        versions = self._versions.get(key)
        if not versions:
            return None
        return versions.get(max(versions) if version is None else version)


LESSONS = LessonRegistry([lesson for module in CONTENT_MODULES for lesson in module.LESSONS])
