"""HTTP API for lessons (read-only; content comes from code, not the database)."""

from fastapi.testclient import TestClient

from app.learning.registry import LESSONS
from app.main import app

client = TestClient(app)
URL = "/api/v1/lessons"


def test_list_returns_summaries_in_learning_order() -> None:
    response = client.get(URL)

    assert response.status_code == 200
    body = response.json()
    assert [item["key"] for item in body] == LESSONS.keys()
    assert body[0]["key"] == "reading-findings"
    assert set(body[0]) == {"key", "version", "title", "category", "summary", "visuals"}


def test_get_returns_the_full_lesson() -> None:
    body = client.get(f"{URL}/evidence-coverage").json()

    assert body["version"] == 1
    assert body["status_guidance"]["warning"].startswith("There is too little data")
    command = body["commands"][0]
    assert command["template"] == "pgrep -a -f system_info.py"
    assert command["placeholders"] == []


def test_a_specific_version_can_be_requested() -> None:
    assert client.get(f"{URL}/evidence-coverage", params={"version": 1}).json()["version"] == 1


def test_unknown_lesson_or_version_is_404() -> None:
    assert client.get(f"{URL}/no-such-lesson").json() == {"detail": "Lesson not found."}
    response = client.get(f"{URL}/evidence-coverage", params={"version": 99})
    assert response.status_code == 404
    assert response.json() == {"detail": "Lesson 'evidence-coverage' has no version 99."}


def test_invalid_version_is_422() -> None:
    assert client.get(f"{URL}/evidence-coverage", params={"version": 0}).status_code == 422
