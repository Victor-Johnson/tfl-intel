import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/check_public_freshness.py"
spec = importlib.util.spec_from_file_location("check_public_freshness", SCRIPT)
assert spec is not None and spec.loader is not None
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)

READY = {"status": "ready", "missing_tables": []}


def test_fresh_and_ready_deployment_has_no_problems() -> None:
    assert monitor.find_problems(READY, {"minutes_since_latest_success": 30}, 30) == []


@pytest.mark.parametrize(
    ("ready", "age", "expected"),
    [
        (READY, 31, "31 minutes old"),
        (READY, None, "No successful ingestion"),
        ({"status": "not_ready", "missing_tables": ["x"]}, 1, "not ready"),
    ],
)
def test_problems_are_reported(
    ready: dict[str, object], age: int | None, expected: str
) -> None:
    problems = monitor.find_problems(ready, {"minutes_since_latest_success": age}, 30)

    assert len(problems) == 1
    assert expected in problems[0]


def test_pasted_whitespace_in_the_url_is_ignored(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    urls: list[str] = []

    def fake_fetch(url: str) -> dict[str, object]:
        urls.append(url)
        return {**READY, "minutes_since_latest_success": 1}

    monkeypatch.setattr(monitor, "fetch_json", fake_fetch)
    monkeypatch.setenv("MONITOR_BASE_URL", " https://tfl.test/ \r\n")

    monitor.main()

    assert urls[0] == "https://tfl.test/ready"
    assert "OK" in capsys.readouterr().out
