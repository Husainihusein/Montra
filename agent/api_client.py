"""Montra agent: send monitoring snapshots to the Montra backend over HTTP."""

import json
import urllib.error
import urllib.request

METRICS_URL = "http://127.0.0.1:8000/api/v1/metrics"

# Seconds to wait for the backend before giving up on this snapshot.
REQUEST_TIMEOUT = 5

# Snapshot fields used only inside the agent, never sent to the backend:
# the monotonic clock and the raw cumulative counters used to calculate rates.
INTERNAL_FIELDS = {"monotonic_time", "counters"}


def build_payload(snapshot: dict) -> dict:
    """Return a copy of the snapshot without internal-only fields."""
    return {key: value for key, value in snapshot.items() if key not in INTERNAL_FIELDS}


def send_snapshot(snapshot: dict, url: str = METRICS_URL) -> bool:
    """POST a snapshot as JSON. Return True if the backend accepted it, False otherwise."""
    body = json.dumps(build_payload(snapshot)).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            print(f"\n[Backend] Snapshot sent (HTTP {response.status})")
            return True
    except urllib.error.HTTPError as error:
        # The backend answered, but with an error status such as 422 (invalid data).
        print(f"\n[Backend] Snapshot rejected (HTTP {error.code})")
        error.close()  # The error carries the backend's response, which must be closed.
        return False
    except urllib.error.URLError as error:
        # The backend could not be reached, e.g. it is not running (connection refused).
        print(f"\n[Backend] Could not reach backend: {error.reason}")
        return False
    except OSError as error:
        # Other network problems, such as a timeout while waiting for the response.
        print(f"\n[Backend] Network error: {error}")
        return False
