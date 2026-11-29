"""HTTP contract tests.

No network: the settings factory is replaced with an unconfigured `Settings`, so
the judge is never called and the transcript path runs in milliseconds. The job
runner is still the real one, which is what makes this an end-to-end check of the
API the React app talks to.
"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from server import main
from src.config import Settings

VTT = """WEBVTT

00:00:01.000 --> 00:00:05.000
Teacher: Good evening everyone, can you hear me?

00:00:07.000 --> 00:00:11.000
Teacher: What would you play here, and why?

00:00:15.000 --> 00:00:22.000
Rohan: I would play the knight to e5 because it attacks the bishop and opens the diagonal.

00:00:26.000 --> 00:00:30.000
Teacher: Well done Rohan, you found the fork.

00:00:33.000 --> 00:00:37.000
Meera: Can I try the other side?

00:00:40.000 --> 00:00:46.000
Teacher: Yes, go ahead Meera, show us your idea on the board.
"""


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(main, "settings", lambda: Settings())
    return TestClient(main.app)


def test_health_reports_no_judge_without_a_key(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["judge"] is False


def test_config_never_leaks_a_key(client: TestClient) -> None:
    body = client.get("/api/config").json()
    assert body["model"] is None
    assert body["asr_available"] is False
    assert not any("key" in name.lower() for name in body)


def test_upload_without_a_file_is_rejected(client: TestClient) -> None:
    response = client.post("/api/analyses", data={"window_min": "20", "with_video": "false"})
    assert response.status_code == 400


def test_unknown_job_is_a_404(client: TestClient) -> None:
    assert client.get("/api/analyses/nope").status_code == 404
    assert client.get("/api/analyses/nope/report").status_code == 404


def test_transcript_upload_round_trip(client: TestClient) -> None:
    created = client.post(
        "/api/analyses",
        files={"transcript": ("class.vtt", VTT.encode("utf-8"), "text/vtt")},
        data={"window_min": "0", "with_video": "false"},
    )
    assert created.status_code == 200
    job_id = created.json()["id"]

    status = {}
    for _ in range(200):
        status = client.get(f"/api/analyses/{job_id}").json()
        if status["status"] in {"done", "failed"}:
            break
        time.sleep(0.02)
    assert status["status"] == "done", status

    payload = client.get(f"/api/analyses/{job_id}/report").json()
    assert payload["report"]["band"] in {"poor", "average", "good", "excellent"}
    assert len(payload["dimensions"]) == 5
    assert payload["timeline"]
    assert payload["markdown"].startswith("# Class quality")
    assert payload["meta"]["used_llm"] is False
