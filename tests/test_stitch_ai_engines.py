"""Real-data contract tests for the Stitch AI endpoints (/api/ai/*).

These pin the honesty rules: only schema keys reach the engines, unentered fields stay
missing, engine failures never produce fabricated numbers, and every payload carries the
research-prototype disclaimer.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from desktop.stitch_ui.ai_engines import FIELD_SCHEMA, coerce_fields
from desktop.stitch_ui.backend import create_app
from desktop.workstation_runtime import ModeConfig


@pytest.fixture(scope="module")
def client():
    app = create_app(initial_mode=ModeConfig(mode="disconnect"), participant_id="TEST-AI-01")
    hub = app.state.hub
    hub.profile["symptom_logs"] = []  # hermetic: earlier runs persisted logs to the branch store
    from src.disease_branches import GLOBAL_BRANCH_STORE

    # snapshot the real runtime state so the test run cannot mutate the user's data
    root = Path(__file__).resolve().parents[1]
    snapshot = {}
    for rel in ("data/branches/pcos/profiles.json", "data/branches/thyroid/profiles.json",
                "data/personal_twin_state.json", "data/personal_twin_events.jsonl"):
        path = root / rel
        if path.exists():
            snapshot[path] = path.read_bytes()

    GLOBAL_BRANCH_STORE.save_profile(hub.active_branch, hub.participant_id, hub.profile)
    with TestClient(app) as c:
        yield c
    app.state.hub.stop_stream()
    for path, blob in snapshot.items():
        path.write_bytes(blob)


def test_features_expose_only_engine_keys(client):
    body = client.get("/api/ai/features").json()
    assert body["branch"] == "pcos"
    keys = [f["key"] for f in body["fields"]]
    assert keys == [f["key"] for f in FIELD_SCHEMA["pcos"]]
    assert "lh_miu_ml" in keys and "amh_ng_ml" in keys
    assert set(body["values"]) == set(keys)


def test_assessment_runs_real_engine_and_reports_missing_inputs(client):
    body = client.get("/api/ai/assessment").json()
    assert body["status"] in ("ok", "error")
    if body["status"] == "error":
        pytest.skip(f"engine unavailable in this environment: {body['error']}")
    assert body["inputs_total"] == len(FIELD_SCHEMA["pcos"])
    assert body["inputs_entered"] == body["inputs_total"] - len(body["missing_inputs"])
    assert body["basis"].startswith("calibrated_ml")
    assert "not a medical device" in body["disclaimer"]
    for metric in body["metrics"]:
        assert metric["value"] not in (None, "", "None")


def test_profile_save_recomputes_with_entered_labs(client):
    payload = {
        "fields": {
            "lh_miu_ml": 13.4,
            "fsh_miu_ml": 5.2,
            "serum_testosterone_ng_dl": 58.0,
            "fasting_glucose": 94,
            "fasting_insulin_uIU_ml": 16.2,
            "cycle_length": 45,
            "hair_growth": True,
            "bmi": 28.1,
            "age_years": 27,
        }
    }
    body = client.post("/api/profile", json=payload).json()
    assert body["ok"] is True
    assert "lh_miu_ml" in body["saved"]
    assessment = body["assessment"]
    assert assessment["status"] == "ok"
    assert assessment["probability_pct"] is not None
    assert assessment["conformal_verdict"]
    assert "lh_miu_ml" not in assessment["missing_inputs"]


def test_unknown_and_out_of_range_fields_are_dropped():
    clean = coerce_fields("pcos", {"lh_miu_ml": 12, "evil_key": 1, "bmi": 999, "amh_ng_ml": "abc"})
    assert clean == {"lh_miu_ml": 12.0}


def test_profile_rejects_payload_without_valid_fields(client):
    body = client.post("/api/profile", json={"fields": {"not_a_field": 5}}).json()
    assert body["ok"] is False
    assert "No recognised" in body["error"]


def test_research_bundle_is_honest_about_thin_data(client):
    body = client.get("/api/ai/research").json()
    assert body["ode"]["status"] in ("ok", "error", "unavailable")
    if body["ode"]["status"] == "ok":
        assert len(body["ode"]["lh"]) == len(body["ode"]["days"])
        assert 0 < len(body["ode"]["days"]) <= 30
    assert body["healing"]["status"] == "insufficient_data"
    assert body["healing"]["needed"] == 3
    assert "not a medical device" in body["disclaimer"]


def test_healing_trend_activates_after_three_logs(client):
    for pain in (7, 5, 3):
        client.post("/api/symptoms", json={"mood": "tired", "pain_score": pain, "fatigue_score": 4})
    body = client.get("/api/ai/research").json()
    assert body["healing"]["status"] == "ok"
    assert body["healing"]["logs"] >= 3
    assert body["healing"]["direction"] == "improving"


def test_branch_switch_changes_field_schema(client):
    body = client.post("/api/branch", json={"branch": "thyroid"}).json()
    assert body["branch"]["id"] == "thyroid"
    features = client.get("/api/ai/features").json()
    keys = [f["key"] for f in features["fields"]]
    assert "tsh" in keys and "free_t3" in keys
    assessment = client.get("/api/ai/assessment?force=1").json()
    assert assessment["branch"] == "thyroid"
    assert assessment["inputs_total"] == len(FIELD_SCHEMA["thyroid"])
    client.post("/api/branch", json={"branch": "pcos"})


def test_clearing_a_field_removes_it_from_the_engine_inputs(client):
    client.post("/api/profile", json={"fields": {"amh_ng_ml": 9.4}})
    before = client.get("/api/ai/assessment?force=1").json()
    assert "amh_ng_ml" not in before["missing_inputs"]
    cleared = client.post("/api/profile", json={"fields": {"amh_ng_ml": None}}).json()
    assert cleared["ok"] is True
    assert "amh_ng_ml" in cleared["cleared"]
    after = client.get("/api/ai/assessment?force=1").json()
    assert "amh_ng_ml" in after["missing_inputs"]


def test_architecture_boundaries_hold_for_every_get_route(client):
    """Every registered GET route must answer without a 500 (catches undefined names/stale contracts)."""
    failures = []
    for route in client.app.routes:
        path = getattr(route, "path", "")
        methods = getattr(route, "methods", set()) or set()
        if "GET" not in methods or "{" in path or path.startswith("/static"):
            continue
        res = client.get(path)
        if res.status_code >= 500:
            failures.append((path, res.status_code, res.text[:120]))
    assert failures == [], failures


def test_static_ui_mounts_the_live_ai_tab():
    import re

    from desktop.stitch_ui.backend import STATIC_DIR

    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    js = (STATIC_DIR / "nexus_bridge.js").read_text(encoding="utf-8")
    assert 'data-tab="ai-engines"' in html
    assert 'id="tab-ai-engines"' in html
    assert "refreshAiEngines" in js
    assert "/api/ai/assessment" in js
    assert "/api/profile" in js
    assert "/api/ai/research" in js

    # every nav button must have a panel and vice versa (no dead tabs)
    nav = set(re.findall(r'data-tab="([a-z-]+)"', html))
    panels = set(re.findall(r'id="tab-([a-z-]+)"', html))
    assert nav == panels
