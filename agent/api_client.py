"""Montra agent: send monitoring snapshots to the Montra backend over HTTP."""

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping

# Where snapshots go unless MONTRA_METRICS_URL says otherwise: a backend run locally with
# Uvicorn. For the Docker Compose backend, published on port 8001, start the agent with
#   MONTRA_METRICS_URL=http://127.0.0.1:8001/api/v1/metrics python system_info.py
DEFAULT_METRICS_URL = "http://127.0.0.1:8000/api/v1/metrics"
METRICS_URL_ENV = "MONTRA_METRICS_URL"


def metrics_url_from_env(environ: Mapping[str, str] = os.environ) -> str:
    """Return the backend's metrics URL: MONTRA_METRICS_URL if set, else the default.

    An unset or blank variable means the default. Anything else must be an http(s) URL
    with a host, otherwise ValueError, so a typo stops the agent at start-up instead of
    failing on every snapshot.
    """
    url = environ.get(METRICS_URL_ENV, "").strip()
    if not url:
        return DEFAULT_METRICS_URL
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(
            f"{METRICS_URL_ENV} must be an http:// or https:// URL with a host, "
            f"e.g. http://127.0.0.1:8001/api/v1/metrics; got {url!r}"
        )
    return url


# Read once when the agent starts.
METRICS_URL = metrics_url_from_env()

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
