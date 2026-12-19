"""Tests for api_client.py. HTTP is mocked, so no backend needs to be running.

Run from the agent folder:  python -m unittest test_api_client -v
"""

import io
import json
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

from api_client import METRICS_URL, build_payload, send_snapshot

SNAPSHOT = {
    "timestamp": "2026-12-17T06:03:28+00:00",
    "monotonic_time": 18342.517,
    "counters": {"network": {"bytes_sent": 48213004, "bytes_received": 913552210}},
    "system": {"hostname": "montra-dev", "os": "Linux 6.8.0-45-generic"},
    "cpu": {"usage_percent": 7.5, "logical_cores": 8, "physical_cores": None},
    "memory": {"total_gb": 15.5, "used_gb": 3.21, "available_gb": 11.87, "usage_percent": 23.4},
    "disk": {"path": "/", "total_gb": 1006.85, "used_gb": 12.4, "free_gb": 943.2, "usage_percent": 1.3},
    "network": {
        "bytes_sent": 48213004,
        "bytes_received": 913552210,
        "elapsed_seconds": None,
        "upload_mb_s": None,
        "download_mb_s": None,
    },
}


def fake_response(status: int) -> MagicMock:
    """Build a stand-in for urlopen()'s response that works in a `with` statement."""
    response = MagicMock()
    response.status = status
    response.__enter__.return_value = response
    return response


class TestBuildPayload(unittest.TestCase):
    def test_removes_monotonic_time(self) -> None:
        payload = build_payload(SNAPSHOT)

        self.assertNotIn("monotonic_time", payload)
        self.assertEqual(payload["system"], SNAPSHOT["system"])

    def test_removes_internal_counters(self) -> None:
        payload = build_payload(SNAPSHOT)

        self.assertNotIn("counters", payload)

    def test_does_not_change_original_snapshot(self) -> None:
        build_payload(SNAPSHOT)

        self.assertIn("monotonic_time", SNAPSHOT)
        self.assertIn("counters", SNAPSHOT)


# print is patched so the tests don't clutter the output with agent messages.
@patch("builtins.print")
@patch("api_client.urllib.request.urlopen")
class TestSendSnapshot(unittest.TestCase):
    def test_successful_send_returns_true(self, mock_urlopen: MagicMock, _print: MagicMock) -> None:
        mock_urlopen.return_value = fake_response(202)

        self.assertTrue(send_snapshot(SNAPSHOT))

    def test_request_is_json_post_to_metrics_url(self, mock_urlopen: MagicMock, _print: MagicMock) -> None:
        mock_urlopen.return_value = fake_response(202)

        send_snapshot(SNAPSHOT)

        request = mock_urlopen.call_args.args[0]
        self.assertEqual(request.full_url, METRICS_URL)
        self.assertEqual(request.get_method(), "POST")
        # urllib stores header names with only the first letter capitalised.
        self.assertEqual(request.get_header("Content-type"), "application/json")

    def test_body_is_snapshot_json_without_internal_fields(
        self, mock_urlopen: MagicMock, _print: MagicMock
    ) -> None:
        mock_urlopen.return_value = fake_response(202)

        send_snapshot(SNAPSHOT)

        request = mock_urlopen.call_args.args[0]
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(body, build_payload(SNAPSHOT))
        self.assertNotIn("monotonic_time", body)
        self.assertNotIn("counters", body)
        # Python None was sent as JSON null and comes back as None.
        self.assertIsNone(body["cpu"]["physical_cores"])

    def test_http_error_returns_false(self, mock_urlopen: MagicMock, _print: MagicMock) -> None:
        mock_urlopen.side_effect = urllib.error.HTTPError(
            METRICS_URL, 422, "Unprocessable Entity", {}, io.BytesIO(b'{"detail": []}')
        )

        self.assertFalse(send_snapshot(SNAPSHOT))

    def test_backend_not_running_returns_false(self, mock_urlopen: MagicMock, _print: MagicMock) -> None:
        mock_urlopen.side_effect = urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))

        self.assertFalse(send_snapshot(SNAPSHOT))

    def test_timeout_returns_false(self, mock_urlopen: MagicMock, _print: MagicMock) -> None:
        mock_urlopen.side_effect = TimeoutError("timed out")

        self.assertFalse(send_snapshot(SNAPSHOT))


if __name__ == "__main__":
    unittest.main()
