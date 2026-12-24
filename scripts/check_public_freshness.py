"""Fail when the public deployment is unreachable, not ready, or stale."""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from typing import Any


def fetch_json(url: str, attempts: int = 3, pause_seconds: float = 10.0) -> Any:
    """Fetch JSON, tolerating a brief blip such as a container restart."""

    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(url, timeout=20) as response:
                return json.load(response)
        except (OSError, ValueError):
            if attempt == attempts:
                raise
            time.sleep(pause_seconds)
    raise AssertionError("unreachable")


def find_problems(ready: Any, freshness: Any, max_age_minutes: int) -> list[str]:
    """Return human-readable reasons the deployment needs attention."""

    problems = []
    if ready.get("status") != "ready":
        problems.append(f"API is not ready; missing: {ready.get('missing_tables')}")
    age = freshness.get("minutes_since_latest_success")
    if age is None:
        problems.append("No successful ingestion has been served")
    elif age > max_age_minutes:
        problems.append(f"Served data is {age} minutes old; limit {max_age_minutes}")
    return problems


def main() -> None:
    base_url = os.environ["MONITOR_BASE_URL"].strip().rstrip("/")
    max_age = int(os.getenv("MONITOR_MAX_AGE_MINUTES", "30"))
    try:
        ready = fetch_json(f"{base_url}/ready")
        freshness = fetch_json(f"{base_url}/api/v1/pipeline/freshness")
    except (OSError, ValueError) as exc:
        sys.exit(f"ALERT: {base_url} did not answer: {exc}")
    if problems := find_problems(ready, freshness, max_age):
        sys.exit("ALERT: " + "; ".join(problems))
    print(f"OK: data is {freshness['minutes_since_latest_success']} minutes old")


if __name__ == "__main__":
    main()
