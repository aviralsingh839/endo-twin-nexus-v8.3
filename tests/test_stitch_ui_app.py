"""End-to-end tests for the 100%-offline exact Stitch Bio-Telemetry Desktop/Mobile App & FastAPI Bridge."""
from __future__ import annotations

import asyncio
import json
import re
import time
import urllib.request

import websockets

from desktop.stitch_ui.app import _find_available_port, _start_backend_thread
from desktop.stitch_ui.backend import STATIC_DIR, create_app
from desktop.workstation_runtime import ModeConfig


def _get_json(url: str):
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def _post_json(url: str, payload: dict):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def test_stitch_ui_is_100_percent_offline_no_external_cdns():
    for fname in (
        "index.html",
        "doctor.html",
        "self_learning_profiles.html",
        "self_learning_intake.html",
        "self_learning_calibrate.html",
    ):
        html = (STATIC_DIR / fname).read_text(encoding="utf-8")
        urls = set(re.findall(r"https?://[^\s\"'<>]+", html))
        external = [
            u for u in urls
            if not any(
                k in u
                for k in (
                    "w3.org",
                    "loinc.org",
                    "snomed.info",
                    "hl7.org",
                    "unitsofmeasure.org",
                    "endo-twin-nexus-v10.onrender.com",
                )
            )
        ]
        assert external == [], f"Unexpected external URLs in offline {fname}: {external}"
        assert "/static/tailwind.js" in html
        assert "/static/fonts_text.css" in html
        assert "/static/fonts_icons.css" in html
    intake_html = (STATIC_DIR / "self_learning_intake.html").read_text(encoding="utf-8")
    assert "Height (Feet)" in intake_html and "Height (Inches)" in intake_html
    assert "Waist-to-Hip" not in intake_html
    assert "/static/nexus_bridge.js" in (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert "/static/doctor_bridge.js" in (STATIC_DIR / "doctor.html").read_text(encoding="utf-8")
    assert "/static/self_learning_bridge.js" in (STATIC_DIR / "self_learning_profiles.html").read_text(encoding="utf-8")


def test_stitch_backend_live_mode_hardware_honesty():
    port = _find_available_port(0)
    app = create_app(initial_mode=ModeConfig(mode="live", port=""), participant_id="TEST-STITCH-LIVE")
    server, _ = _start_backend_thread(app, host="127.0.0.1", port=port)
    base = f"http://127.0.0.1:{port}"
    try:
        for route in ("/", "/doctor", "/self-learning", "/self-learning/register", "/self-learning/calibrate"):
            with urllib.request.urlopen(f"{base}{route}", timeout=5) as r:
                assert r.status == 200
                assert "ENDO-TWIN" in r.read().decode("utf-8")

        # All offline static assets load cleanly
        for asset in (
            "/static/tailwind.js",
            "/static/fonts_text.css",
            "/static/fonts_icons.css",
            "/static/nexus_bridge.js",
            "/static/doctor_bridge.js",
            "/static/self_learning_bridge.js",
            "/static/assets/logo.svg",
            "/static/assets/avatar.svg",
            "/static/manifest.json",
        ):
            with urllib.request.urlopen(f"{base}{asset}", timeout=5) as r:
                assert r.status == 200, f"Missing static asset {asset}"

        code, st = _get_json(f"{base}/api/state")
        assert code == 200
        assert st["patient"]["id"] == "TEST-STITCH-LIVE"
        assert "cloud" in st
        # Strict hardware honesty: no fake readings when disconnected
        assert st["hardware"]["connected"] is False
        assert st["hardware"]["provenance"] == "DISCONNECTED"
        assert st["telemetry"] == {}

        # Doctor roster, cloud status, and Self-Learning profile store endpoints
        code, roster = _get_json(f"{base}/api/doctor/roster")
        assert code == 200 and "patients" in roster
        code, cloud_st = _get_json(f"{base}/api/cloud/status")
        assert code == 200 and "server_url" in cloud_st
        code, sl_profs = _get_json(f"{base}/api/self_learning/profiles")
        assert code == 200 and "profiles" in sl_profs
        code, cal_step = _post_json(f"{base}/api/self_learning/calibrate_step", {"step": "ppg"})
        assert code == 200 and cal_step["ok"] is True
    finally:
        app.state.hub.stop_stream()
        server.should_exit = True


def test_stitch_backend_demo_stream_branches_exports_and_ws():
    port = _find_available_port(0)
    app = create_app(initial_mode=ModeConfig(mode="demo"), participant_id="TEST-STITCH-DEMO")
    server, _ = _start_backend_thread(app, host="127.0.0.1", port=port)
    base = f"http://127.0.0.1:{port}"
    try:
        time.sleep(0.3)

        code, st = _get_json(f"{base}/api/state")
        assert code == 200
        assert st["hardware"]["provenance"] == "DEMO_SIMULATION"
        assert st["hardware"]["connected"] is True
        assert st["hardware"]["sample_count"] > 0

        # Switch across all 5 disease branches
        for b in ("pcos", "endometriosis", "diabetes", "autonomic_pots", "thyroid"):
            sc, body = _post_json(f"{base}/api/branch", {"branch": b})
            assert sc == 200
            assert body["branch"]["id"] == b

        # Calibration start
        sc, cal = _post_json(f"{base}/api/calibrate/start", {})
        assert sc == 200 and cal["ok"] is True and cal["duration_s"] == 60

        # Symptom logging
        sc, sym = _post_json(
            f"{base}/api/symptoms",
            {"mood": "Calm", "pain_score": 2, "fatigue_score": 3, "cycle_day": 14, "notes": "Test"},
        )
        assert sc == 200 and sym["ok"] is True

        # Exports: CP3 CSV, HL7 FHIR R4, SHA-256 Dossier
        with urllib.request.urlopen(f"{base}/api/export/cp3", timeout=5) as r:
            assert r.status == 200
            assert "hr_bpm" in r.read().decode("utf-8")

        with urllib.request.urlopen(f"{base}/api/export/fhir", timeout=5) as r:
            assert r.status == 200
            bundle = json.loads(r.read().decode("utf-8"))
            assert bundle.get("resourceType") == "Bundle"

        with urllib.request.urlopen(f"{base}/api/export/dossier", timeout=5) as r:
            assert r.status == 200
            sha = r.headers.get("X-Dossier-SHA256", "")
            assert len(sha) == 64

        # Live WebSocket telemetry frame
        async def _check_ws():
            async with websockets.connect(f"ws://127.0.0.1:{port}/ws/telemetry") as ws:
                raw = await asyncio.wait_for(ws.recv(), timeout=3.0)
                return json.loads(raw)

        ws_msg = asyncio.run(_check_ws())
        assert ws_msg["hardware"]["provenance"] == "DEMO_SIMULATION"
        assert "waves" in ws_msg
    finally:
        app.state.hub.stop_stream()
        server.should_exit = True


def test_stitch_backend_ble_scan_and_connect_mode(monkeypatch):
    from src.serial_io.ble_reader import BLEReader

    fake_devices = [
        {
            "name": "ENDO-TWIN-BLE",
            "address": "AA:BB:CC:DD:EE:FF",
            "rssi": -54,
            "is_endo_twin": True,
            "label": "ENDO-TWIN-BLE (AA:BB:CC:DD:EE:FF) [-54 dBm]",
        }
    ]
    monkeypatch.setattr(BLEReader, "scan_devices", staticmethod(lambda timeout_s=4.0: list(fake_devices)))
    monkeypatch.setattr(BLEReader, "start", lambda self: None)
    monkeypatch.setattr(BLEReader, "stop", lambda self: None)

    port = _find_available_port(0)
    app = create_app(initial_mode=ModeConfig(mode="disconnect"), participant_id="TEST-STITCH-BLE")
    server, _ = _start_backend_thread(app, host="127.0.0.1", port=port)
    base = f"http://127.0.0.1:{port}"
    try:
        # Static assets wire BLE UI & real Nexus GATT UUID
        idx_html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        bridge_js = (STATIC_DIR / "nexus_bridge.js").read_text(encoding="utf-8")
        assert "4e455855-532d-454e" in idx_html
        assert "mountWearableConnectPanel" in bridge_js
        assert "/api/wearable/ble/scan" in bridge_js

        code, ports_info = _get_json(f"{base}/api/wearable/ports")
        assert code == 200
        assert ports_info["ble_default"] == "ENDO-TWIN-BLE"
        assert isinstance(ports_info["ble_available"], bool)

        code, scan_res = _get_json(f"{base}/api/wearable/ble/scan?timeout=1")
        assert code == 200 and scan_res["ok"] is True
        assert len(scan_res["devices"]) == 1
        assert scan_res["devices"][0]["address"] == "AA:BB:CC:DD:EE:FF"

        code, conn_res = _post_json(
            f"{base}/api/wearable/connect",
            {"mode": "ble", "ble_device": "ENDO-TWIN-BLE (AA:BB:CC:DD:EE:FF) [-54 dBm]"},
        )
        assert code == 200 and conn_res["ok"] is True and conn_res["mode"] == "ble"
        assert conn_res["state"]["hardware"]["provenance"] == "CONNECTING_BLE"
        assert conn_res["state"]["hardware"]["connected"] is False
        assert conn_res["state"]["hardware"]["port"] == "BLE:AA:BB:CC:DD:EE:FF"

        code, disc_res = _post_json(f"{base}/api/wearable/connect", {"mode": "disconnect"})
        assert code == 200 and disc_res["ok"] is True
        assert disc_res["state"]["hardware"]["provenance"] == "DISCONNECTED"
    finally:
        app.state.hub.stop_stream()
        server.should_exit = True

