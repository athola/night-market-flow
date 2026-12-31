"""Regression tests for verified API-review findings in oracle."""

from __future__ import annotations

import http.client
import json
import threading
from pathlib import Path

import pytest

from oracle.daemon import InferenceDaemon


@pytest.fixture
def live_daemon(tmp_path: Path):
    models = tmp_path / "models"
    models.mkdir()
    (models / "m.yaml").write_text("weights: {a: 1.0}\nintercept: 0.0\n")
    daemon = InferenceDaemon(models_dir=models, port_file=tmp_path / "port")
    thread = threading.Thread(target=daemon.serve_forever, daemon=True)
    thread.start()
    yield daemon
    daemon.shutdown()


def _post(port: int, body: bytes) -> tuple[int, dict]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(
            "POST", "/infer", body=body, headers={"Content-Type": "application/json"}
        )
        resp = conn.getresponse()
        return resp.status, json.loads(resp.read())
    finally:
        conn.close()


def test_non_object_json_body_gets_400(live_daemon: InferenceDaemon):
    status, body = _post(live_daemon.port, b"[1]")
    assert status == 400
    assert "JSON object" in body["error"]


def test_empty_model_yaml_fails_at_startup(tmp_path: Path):
    models = tmp_path / "models"
    models.mkdir()
    (models / "empty.yaml").write_text("")
    with pytest.raises(ValueError, match="empty"):
        InferenceDaemon(models_dir=models)


def test_missing_models_dir_fails_at_startup(tmp_path: Path):
    with pytest.raises(ValueError, match="models"):
        InferenceDaemon(models_dir=tmp_path / "nope")
