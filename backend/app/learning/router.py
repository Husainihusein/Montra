"""Read-only HTTP API for lessons."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.learning.registry import LESSONS
from app.learning.schemas import Lesson, LessonSummary

router = APIRouter(prefix="/api/v1/lessons", tags=["lessons"])


@router.get("")
def list_lessons() -> list[LessonSummary]:
    """The latest version of every lesson, in learning order."""
    return [lesson.to_summary() for lesson in LESSONS.ordered()]


@router.get("/{key}")
def get_lesson(
    key: str,
    version: Annotated[int | None, Query(ge=1, description="A specific version; latest if omitted.")] = None,
) -> Lesson:
    """One lesson: the latest version, or the requested one."""
    lesson = LESSONS.get(key, version)
    if lesson is None:
        detail = "Lesson not found." if LESSONS.get(key) is None else f"Lesson {key!r} has no version {version}."
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=detail)
    return lesson
