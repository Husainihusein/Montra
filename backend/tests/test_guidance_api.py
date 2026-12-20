"""HTTP API for finding guidance. The database session is mocked (see conftest.py).

Investigations are created through the real POST endpoint (engine and rules included), and the
stored record it produced is then served back to the guidance endpoint, as PostgreSQL would.
"""

from dataclasses import asdict
from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.guidance.resolve import placeholder_values
from app.guidance.schemas import CURRENT_STATE_NOTE
from app.investigations.evidence import InterfaceSample
from app.investigations.router import utc_now
from app.investigations.schemas import EvidenceRef
from app.learning.registry import LESSONS
from app.main import app
from app.models import InvestigationRecord, MetricSnapshotRecord
from investigation_factories import WINDOW_START, make_samples

client = TestClient(app)
NOW = WINDOW_START + timedelta(minutes=15)
INVESTIGATION_ID = 7

pytestmark = pytest.mark.usefixtures("db_session")


@pytest.fixture(autouse=True)
def fixed_clock():
    app.dependency_overrides[utc_now] = lambda: NOW
    yield
    app.dependency_overrides.pop(utc_now, None)


def to_row(sample) -> MetricSnapshotRecord:
    values = asdict(sample)
    interfaces = values.pop("interfaces")
    values["id"] = values.pop("snapshot_id")
    values["network_interfaces"] = None if interfaces is None else list(interfaces)
    values.update(hostname="montra-dev", os="Linux", physical_cores=4, memory_used_gb=4.0,
                  network_bytes_sent=0, network_bytes_received=0)
    return MetricSnapshotRecord(**values)


def stored_investigation(db_session: MagicMock, samples, scope: str = "all") -> InvestigationRecord:
    """Create an investigation through the API, then serve its record to later GETs."""
    db_session.scalar.return_value = 1
    db_session.scalars.return_value.all.return_value = [to_row(sample) for sample in samples]

    def assign_ids():
        record = db_session.add.call_args.args[0]
        record.id = INVESTIGATION_ID
        for index, finding in enumerate(record.findings, start=100):
            finding.id = index

    db_session.flush.side_effect = assign_ids
    assert client.post("/api/v1/investigations", json={"hostname": "montra-dev", "scope": scope}).status_code == 201
    record = db_session.add.call_args.args[0]
    db_session.reset_mock()
    db_session.flush.side_effect = None
    db_session.scalars.return_value.first.return_value = record
    return record


def finding_id(record: InvestigationRecord, rule_id: str) -> int:
    return next(finding.id for finding in record.findings if finding.rule_id == rule_id)


def guidance(finding: int, investigation: int = INVESTIGATION_ID):
    return client.get(f"/api/v1/investigations/{investigation}/findings/{finding}/guidance")


# --- Finding ids in investigation responses -------------------------------------------


def test_investigation_findings_carry_their_database_id(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150))

    findings = client.get(f"/api/v1/investigations/{INVESTIGATION_ID}").json()["findings"]

    assert {finding["rule_id"]: finding["id"] for finding in findings} == {
        finding.rule_id: finding.id for finding in record.findings
    }
    # Every existing field is still there.
    assert set(findings[0]) == {
        "id", "rule_id", "rule_version", "category", "lesson_key", "status", "title", "summary",
        "observations", "reasoning", "evidence_refs",
    }


# --- Guided findings ----------------------------------------------------------------------


def test_guidance_for_high_load_with_idle_cpus(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150, load_1=12.0, cpu_usage_percent=20.0))
    load_id = finding_id(record, "cpu.load")

    response = guidance(load_id)

    assert response.status_code == 200
    body = response.json()
    assert (body["investigation_id"], body["finding_id"], body["rule_id"], body["rule_version"], body["status"]) == (
        INVESTIGATION_ID, load_id, "cpu.load", 1, "warning"
    )
    assert body["window_start"] == "2026-12-19T10:00:00Z"
    assert body["window_end"] == "2026-12-19T10:15:00Z"
    assert body["current_state_note"] == CURRENT_STATE_NOTE
    assert body["lesson"]["key"] == "load-average"
    assert body["lesson_guidance"] is None

    stages = body["guidance"]
    assert (stages["version"], stages["variant"]) == (2, "waiting-not-computing")


def test_measurements_are_the_findings_own_observations(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150, load_1=12.0, cpu_usage_percent=95.0))
    load = next(finding for finding in record.findings if finding.rule_id == "cpu.load")
    observations = {observation["key"]: observation for observation in load.observations}

    measured = guidance(load.id).json()["guidance"]["understand"]["measured"]

    assert [item["key"] for item in measured] == ["load_1_per_core.mean", "load_1_per_core.max", "logical_cores.latest", "load.trend"]
    for item in measured:
        stored = observations[item["key"]]
        assert (item["label"], item["value"], item["unit"]) == (stored["label"], stored["value"], stored["unit"])


def test_commands_and_terms_come_from_the_lessons(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150, load_1=12.0, cpu_usage_percent=20.0))

    stages = guidance(finding_id(record, "cpu.load")).json()["guidance"]

    lesson = LESSONS.get("load-average")
    vmstat = next(command for command in lesson.commands if command.id == "vmstat-run-queue")
    step = stages["investigate"][0]
    assert step["command"]["lesson"] == "load-average"
    assert step["command"]["command"] == vmstat.model_dump(mode="json")
    assert step["command"]["values"] == {}
    assert step["readings"]

    d_state = next(term for term in lesson.terms if term.term == "Uninterruptible sleep (D state)")
    assert stages["learn"]["terms"][0] == {"term": d_state.term, "definition": d_state.definition, "lesson": "load-average"}
    assert [link["key"] for link in stages["learn"]["lessons"]] == ["load-average", "iowait"]


def test_related_findings_carry_their_ids_and_stored_status(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150, load_1=12.0, cpu_usage_percent=20.0))
    by_rule = {finding.rule_id: finding for finding in record.findings}

    related = guidance(by_rule["cpu.load"].id).json()["guidance"]["learn"]["related_findings"]

    assert [item["rule_id"] for item in related] == ["cpu.iowait", "disk.iowait_correlation", "disk.io_activity"]
    for item in related:
        stored = by_rule[item["rule_id"]]
        assert (item["finding_id"], item["title"], item["status"]) == (stored.id, stored.title, stored.status)


def test_related_findings_outside_the_scope_are_left_out(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150, load_1=12.0, cpu_usage_percent=20.0), scope="cpu")

    related = guidance(finding_id(record, "cpu.load")).json()["guidance"]["learn"]["related_findings"]

    assert [item["rule_id"] for item in related] == ["cpu.iowait"]


def test_runtime_action_is_an_example_with_its_placeholder_explained(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150, load_1=12.0, cpu_usage_percent=95.0))

    actions = {action["id"]: action for action in guidance(finding_id(record, "cpu.load")).json()["guidance"]["resolve"]["actions"]}

    renice = actions["lower-priority"]
    assert renice["kind"] == "runtime"
    assert renice["example_command"] == "renice --priority 10 -p {pid}"
    assert set(renice["placeholders"]) == {"pid"}
    assert renice["rollback"] and renice["risks"] and renice["side_effects"] and renice["prerequisites"]
    assert renice["verify_commands"][0]["command"]["id"] == "pidstat-cpu"
    stop = actions["stop-runaway-process"]
    assert (stop["kind"], stop["example_command"], stop["placeholders"]) == ("disruptive", None, {})


def test_unknown_finding_is_about_missing_evidence(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150, old_agent=True))

    body = guidance(finding_id(record, "cpu.load")).json()

    stages = body["guidance"]
    assert body["status"] == "unknown"
    assert stages["variant"] == "not-enough-data"
    assert stages["understand"]["measured"] == []
    assert {step["command"]["lesson"] for step in stages["investigate"]} == {"evidence-coverage"}
    assert {action["kind"] for action in stages["resolve"]["actions"]} == {"advice"}


def test_ok_finding_has_nothing_to_fix(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150))

    stages = guidance(finding_id(record, "cpu.load")).json()["guidance"]

    assert stages["variant"] == "within-capacity"
    assert stages["resolve"]["actions"] == []


# --- Findings without guidance --------------------------------------------------------------


def test_network_measured_values_show_the_most_severe_interface(db_session: MagicMock) -> None:
    interfaces = lambda i: (InterfaceSample("eth0", 0, 0, 0, 0), InterfaceSample("docker0", 0, 1 if i % 2 else 0, 0, 0))
    record = stored_investigation(db_session, make_samples(150, interfaces=interfaces))

    body = guidance(finding_id(record, "network.errors_drops")).json()
    stages = body["guidance"]

    assert body["status"] == "critical"
    assert stages["variant"] == "frequent-errors"
    keys = [item["key"] for item in stages["understand"]["measured"]]
    assert keys == [
        "interface.docker0.errors_total",
        "interface.docker0.error_interval_share",
        "interface.docker0.drops_total",
        "interface.docker0.intervals",
    ]
    # Two interfaces: commands keep the placeholder instead of guessing one.
    assert all(step["command"]["values"] == {} for step in stages["investigate"])


def test_network_commands_name_the_only_interface(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150, interfaces=lambda i: (InterfaceSample("eth0", 1 if i % 2 else 0, 0, 0, 0),)))

    stages = guidance(finding_id(record, "network.errors_drops")).json()["guidance"]

    filled = [step["command"]["values"] for step in stages["investigate"] if "{interface}" in step["command"]["command"]["template"]]
    assert filled and all(values == {"interface": "eth0"} for values in filled)
    assert [item["key"] for item in stages["understand"]["measured"]][0] == "interface.eth0.errors_total"


def test_findings_from_other_rule_versions_fall_back_to_the_lesson(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150))
    load = next(finding for finding in record.findings if finding.rule_id == "cpu.load")
    load.rule_version = 99

    body = guidance(load.id).json()

    assert body["guidance"] is None
    assert body["lesson_guidance"] == LESSONS.get("load-average").status_guidance["ok"]


def test_observations_missing_from_an_older_finding_are_left_out(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150, load_1=12.0, cpu_usage_percent=95.0))
    load = next(finding for finding in record.findings if finding.rule_id == "cpu.load")
    load.observations = [observation for observation in load.observations if observation["key"] != "load.trend"]

    measured = guidance(load.id).json()["guidance"]["understand"]["measured"]

    assert "load.trend" not in [item["key"] for item in measured]


# --- Addressing and safety -------------------------------------------------------------------


def test_unknown_investigation_is_404(db_session: MagicMock) -> None:
    db_session.scalars.return_value.first.return_value = None

    response = guidance(100, investigation=999)

    assert response.status_code == 404
    assert response.json()["detail"] == "Investigation not found."


def test_finding_from_another_investigation_is_404(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150))

    response = guidance(max(finding.id for finding in record.findings) + 1)

    assert response.status_code == 404
    assert response.json()["detail"] == "Finding not found in this investigation."


@pytest.mark.parametrize(
    ("investigation", "finding", "detail"),
    [
        (0, 100, "Investigation not found."),
        (-1, 100, "Investigation not found."),
        (2**63, 100, "Investigation not found."),
        (INVESTIGATION_ID, 0, "Finding not found in this investigation."),
        (INVESTIGATION_ID, 2**63, "Finding not found in this investigation."),
    ],
)
def test_impossible_ids_are_404_without_a_query(db_session: MagicMock, investigation, finding, detail) -> None:
    response = guidance(finding, investigation=investigation)

    assert (response.status_code, response.json()["detail"]) == (404, detail)
    db_session.scalars.assert_not_called()


def test_non_numeric_ids_are_rejected_like_other_endpoints() -> None:
    assert guidance("abc").status_code == 422


def test_guidance_is_read_only_and_deterministic(db_session: MagicMock) -> None:
    record = stored_investigation(db_session, make_samples(150, load_1=12.0, cpu_usage_percent=20.0))
    findings_before = [(finding.id, finding.status, finding.observations) for finding in record.findings]

    first = guidance(finding_id(record, "cpu.load")).json()
    second = guidance(finding_id(record, "cpu.load")).json()

    assert first == second
    for method in ("add", "add_all", "delete", "merge", "flush", "commit", "execute"):
        getattr(db_session, method).assert_not_called()
    assert [(finding.id, finding.status, finding.observations) for finding in record.findings] == findings_before


# --- Placeholder values ---------------------------------------------------------------------


def test_placeholders_are_filled_only_with_one_safe_subject() -> None:
    device = EvidenceRef(kind="device", name="sdd", path="/")
    assert placeholder_values([device]) == {"device": "sdd", "mount": "/"}

    two_interfaces = [EvidenceRef(kind="interface", name="eth0"), EvidenceRef(kind="interface", name="eth1")]
    assert placeholder_values(two_interfaces) == {}

    unsafe = [EvidenceRef(kind="device", name="sda; reboot", path="/srv/../etc")]
    assert placeholder_values(unsafe) == {}

    assert placeholder_values([EvidenceRef(kind="series", metric="load_1")]) == {}


def test_measured_values_follow_the_interface_that_had_errors(db_session: MagicMock) -> None:
    # eth0 drops often (listed first, named in the title); wlan0 had one error, which chose the variant.
    interfaces = lambda i: (InterfaceSample("eth0", 0, 0, 5 if i % 2 else 0, 0), InterfaceSample("wlan0", 1 if i == 7 else 0, 0, 0, 0))
    record = stored_investigation(db_session, make_samples(150, interfaces=interfaces))
    network = next(finding for finding in record.findings if finding.rule_id == "network.errors_drops")

    body = guidance(network.id).json()

    assert network.title == "Frequent packet drops on eth0"
    assert body["guidance"]["variant"] == "errors-seen"
    measured = body["guidance"]["understand"]["measured"]
    assert {item["key"].split(".")[1] for item in measured} == {"wlan0"}
    assert measured[0]["label"] == "wlan0: errors (in + out)" and measured[0]["value"] == 1
