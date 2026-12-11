"""FastAPI + WebSocket backend for the exact Stitch Bio-Telemetry Twin Core UI.

Connects the 100%-offline HTML/Tailwind/JS interface directly to:
- ESP32-S3 wearable hardware (USB Serial, Wi-Fi TCP, BLE) via StreamingFeatureProcessor
- Explicitly labeled DemoSensorStream when launched with --demo (strict hardware honesty)
- Patient-isolated GLOBAL_BRANCH_STORE & BranchSelfLearningTwin (all 5 disease branches)
- Welford Online Engine (PersonalAdaptiveModel) for Z-score baseline tracking
- HL7 FHIR R4 Bundle export (FHIRExporter)
- SHA-256 Clinical Dossier PDF export (ClinicalDossierPDFGenerator)
- 60-second gated calibration, symptom/cycle logging, and $CP3 CSV packet logging
"""
from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import json
import re
import socket
import tempfile
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional

import os

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from desktop.stitch_ui.security import (
    ABSOLUTE_TIMEOUT,
    COOKIE_NAME,
    AuthError,
    AuthStore,
    SessionManager,
    is_loopback,
)

from core.interoperability.fhir_exporter import FHIRExporter
from desktop.stitch_ui.ai_engines import FIELD_SCHEMA, coerce_fields, run_assessment
from desktop.workstation_runtime import ModeConfig, StreamingFeatureProcessor
from src.disease_branches import (
    BranchSelfLearningTwin,
    DiseaseBranchType,
    GLOBAL_BRANCH_STORE,
    get_branch_meta,
)
from src.personal_twin.adaptive_model import PersonalAdaptiveModel
from src.personal_twin.profile_store import get_active_participant, resolve_patient_name
from src.serial_io.arduino_reader import ArduinoReader
from src.serial_io.ble_reader import BLEReader
from src.serial_io.network_reader import NetworkReader
from src.utils.demo_stream import DemoSensorStream
from src.utils.pdf_clinical_dossier import ClinicalDossierPDFGenerator, compute_dossier_hash

STATIC_DIR = Path(__file__).resolve().parent / "static"


def get_lan_ip() -> str:
    """Return local LAN IP address for offline mobile access on the same Wi-Fi/hotspot."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def scan_serial_ports() -> List[Dict[str, str]]:
    """Return available USB/Serial ports for ESP32-S3 wearable connection (excludes dummy /dev/ttyS*)."""
    ports: List[Dict[str, str]] = []
    try:
        from serial.tools import list_ports

        valid_devices = set(ArduinoReader.available_ports())
        for p in list_ports.comports():
            if p.device not in valid_devices:
                continue
            ports.append(
                {
                    "device": p.device,
                    "description": p.description or "Serial Device",
                    "hwid": p.hwid or "",
                }
            )
    except Exception:
        pass
    return ports


class BranchSwitchRequest(BaseModel):
    branch: str


class ConnectRequest(BaseModel):
    mode: str = "serial"  # "serial" | "wifi" | "ble" | "demo" | "disconnect"
    port: str = ""
    host: str = "192.168.4.1"
    tcp_port: int = 7777
    baud: int = 115200
    ble_device: str = "ENDO-TWIN-BLE"


class SymptomLogRequest(BaseModel):
    mood: str = "Balanced"
    pain_score: int = 2
    fatigue_score: int = 3
    cycle_day: Optional[int] = None
    notes: str = ""


class CloudLoginRequest(BaseModel):
    username: str
    password: str
    server_url: str = "https://endo-twin-nexus-v10.onrender.com"
    register: bool = False
    display_name: str = ""


class ProfileUpdateRequest(BaseModel):
    fields: Dict[str, Any] = {}
    recalculate: bool = True


class NexusTelemetryHub:
    """Thread-safe hub connecting real ESP32-S3 hardware, Welford twin, 5 disease branches, and Cloud Sync."""

    def __init__(self, initial_mode: Optional[ModeConfig] = None, participant_id: Optional[str] = None):
        import os

        self.mode = initial_mode or ModeConfig(mode="live")
        self.active_branch: str = DiseaseBranchType.PCOS.value
        self.participant_id: str = participant_id or self._resolve_default_participant()
        self.profile: Dict[str, Any] = self._load_isolated_profile()
        self.patient_name: str = resolve_patient_name(self.participant_id, self.profile)

        self.branch_twin = BranchSelfLearningTwin(self.active_branch, self.participant_id)
        self.welford = PersonalAdaptiveModel(participant_id=self.participant_id)

        from src.core.raw_calibration import RawAutoCalibrator

        self.auto_calibrator = RawAutoCalibrator()
        self.processor = StreamingFeatureProcessor()
        self._reader: Any = None
        self._demo_stream: Optional[DemoSensorStream] = None
        self._stop_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        # Cloud Sync state (connects PC <-> Render Cloud <-> Android Mobile App)
        self.cloud_url: str = os.environ.get("ENDO_TWIN_CLOUD_URL", "https://endo-twin-nexus-v10.onrender.com")
        self.cloud_client: Any = None
        self.cloud_username: Optional[str] = None
        self.cloud_connected: bool = False
        self.cloud_last_sync: Optional[str] = None
        self.cloud_mobile_events: List[Dict[str, Any]] = []
        self.cloud_error: Optional[str] = None

        # Hardware-honest state (NEVER fabricated when live hardware is disconnected)
        self.connected: bool = False
        self.connection_port: str = ""
        self.provenance: str = "DEMO_SIMULATION" if self.mode.mode == "demo" else "DISCONNECTED"
        self.connection_detail: str = (
            "DEMO SIMULATION (Synthetic Stream — No Hardware)"
            if self.mode.mode == "demo"
            else "ESP32-S3 Disconnected — Awaiting USB Serial / Wi-Fi / BLE"
        )
        self.latest_sample: Dict[str, Any] = {}
        self.latest_features: Dict[str, Any] = {}
        self._ai_cache: Dict[str, Any] = {}
        self._ai_ts: float = 0.0
        self._ports_cache: List[Dict[str, str]] = []
        self._ports_ts: float = 0.0
        self._lan_cache: str = ""
        self._lan_ts: float = 0.0
        self.sample_count: int = 0
        self.last_packet_ts: float = 0.0
        self.packet_log: Deque[Dict[str, Any]] = deque(maxlen=2500)
        self.ppg_wave: Deque[float] = deque(maxlen=120)
        self.gsr_wave: Deque[float] = deque(maxlen=120)
        self.imu_wave: Deque[float] = deque(maxlen=120)

        # Calibration state
        self.calibrating: bool = False
        self.calibration_started_ts: float = 0.0
        self.calibration_duration_s: int = 60

        self.start_stream(self.mode)

    @staticmethod
    def _ble_label(raw_target: str) -> str:
        """Normalise 'ENDO-TWIN-BLE (AA:BB:CC:DD:EE:FF) [-54 dBm]' → 'BLE:AA:BB:CC:DD:EE:FF'."""
        match = re.search(r"((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2})", raw_target or "")
        if match:
            return f"BLE:{match.group(1).upper()}"
        return f"BLE:{(raw_target or 'ENDO-TWIN-BLE').strip()}"

    def _resolve_default_participant(self) -> str:
        try:
            pid = get_active_participant()
            if pid:
                return str(pid)
        except Exception:
            pass
        patients = GLOBAL_BRANCH_STORE.list_patients(self.active_branch)
        if patients:
            return patients[0]
        return "NX-8821"

    def _load_isolated_profile(self) -> Dict[str, Any]:
        prof = GLOBAL_BRANCH_STORE.get_profile(self.active_branch, self.participant_id)
        if not prof:
            meta = get_branch_meta(self.active_branch)
            prof = dict(meta.default_profile)
            prof["patient_id"] = self.participant_id
            GLOBAL_BRANCH_STORE.save_profile(self.active_branch, self.participant_id, prof)
        return prof

    def switch_branch(self, branch_key: str) -> Dict[str, Any]:
        key = branch_key.strip().lower()
        alias_map = {
            "pcos": DiseaseBranchType.PCOS.value,
            "endo": DiseaseBranchType.ENDOMETRIOSIS.value,
            "endometriosis": DiseaseBranchType.ENDOMETRIOSIS.value,
            "diabetes": DiseaseBranchType.DIABETES.value,
            "pots": DiseaseBranchType.AUTONOMIC_POTS.value,
            "autonomic_pots": DiseaseBranchType.AUTONOMIC_POTS.value,
            "thyroid": DiseaseBranchType.THYROID.value,
        }
        resolved = alias_map.get(key, DiseaseBranchType.PCOS.value)
        with self._lock:
            self.active_branch = resolved
            self.profile = self._load_isolated_profile()
            self.patient_name = resolve_patient_name(self.participant_id, self.profile)
            self.branch_twin = BranchSelfLearningTwin(self.active_branch, self.participant_id)
        return self.get_state_snapshot()

    def stop_stream(self) -> None:
        self._stop_event.set()
        if self._reader is not None:
            try:
                self._reader.stop()
            except Exception:
                pass
            self._reader = None
        if self._worker_thread is not None and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=1.5)
        self._worker_thread = None

    def start_stream(self, mode: ModeConfig) -> None:
        self.stop_stream()
        self.mode = mode
        self._stop_event.clear()

        with self._lock:
            self.connected = False
            self.connection_port = ""
            self.latest_sample = {}
            self.latest_features = {}
            self.ppg_wave.clear()
            self.gsr_wave.clear()
            self.imu_wave.clear()

            if mode.mode == "demo":
                self.provenance = "DEMO_SIMULATION"
                self.connection_port = "DEMO"
                self.connection_detail = "DEMO SIMULATION · Synthetic Stream (No Hardware)"
                self._worker_thread = threading.Thread(target=self._run_demo_loop, daemon=True)
                self._worker_thread.start()
            elif mode.mode in ("serial", "live"):
                port = mode.port
                if not port:
                    avail = scan_serial_ports()
                    if avail:
                        port = avail[0]["device"]
                if port:
                    self.connection_port = str(port)
                    self.provenance = "CONNECTING_SERIAL"
                    self.connection_detail = f"Connecting ESP32-S3 on {port} ({mode.baud} baud)..."
                    try:
                        self._reader = ArduinoReader(port=port, baud=mode.baud)
                        self._reader.start()
                        self._worker_thread = threading.Thread(target=self._run_reader_loop, args=(port,), daemon=True)
                        self._worker_thread.start()
                    except Exception as exc:
                        self.provenance = "DISCONNECTED"
                        self.connection_detail = f"Serial open failed ({port}): {exc}"
                else:
                    self.provenance = "DISCONNECTED"
                    self.connection_detail = "ESP32-S3 Disconnected — No USB Serial Port Detected"
            elif mode.mode == "ble":
                raw_target = getattr(mode, "ble_device", "") or "ENDO-TWIN-BLE"
                target = BLEReader.parse_target(raw_target)
                self.connection_port = self._ble_label(raw_target)
                if not BLEReader.is_available():
                    self.provenance = "DISCONNECTED"
                    self.connection_detail = "BLE unavailable — install bleak (pip install bleak)"
                else:
                    self.provenance = "CONNECTING_BLE"
                    self.connection_detail = f"Scanning & connecting ESP32-S3 BLE GATT ({target})..."
                    try:
                        self._reader = BLEReader(device_address_or_name=target)
                        self._reader.start()
                        self._worker_thread = threading.Thread(
                            target=self._run_reader_loop,
                            args=(f"BLE · {target}",),
                            daemon=True,
                        )
                        self._worker_thread.start()
                    except Exception as exc:
                        self.provenance = "DISCONNECTED"
                        self.connection_detail = f"BLE connect failed ({target}): {exc}"
            elif mode.mode == "wifi":
                self.connection_port = f"{mode.host}:{mode.tcp_port}"
                self.provenance = "CONNECTING_WIFI"
                self.connection_detail = f"Connecting ESP32-S3 Wi-Fi TCP {mode.host}:{mode.tcp_port}..."
                try:
                    self._reader = NetworkReader(host=mode.host, port=mode.tcp_port)
                    self._reader.start()
                    self._worker_thread = threading.Thread(
                        target=self._run_reader_loop,
                        args=(f"{mode.host}:{mode.tcp_port}",),
                        daemon=True,
                    )
                    self._worker_thread.start()
                except Exception as exc:
                    self.provenance = "DISCONNECTED"
                    self.connection_detail = f"Wi-Fi TCP failed: {exc}"
            else:
                self.provenance = "DISCONNECTED"
                self.connection_detail = "ESP32-S3 Disconnected — Awaiting Hardware"

    def _ingest_sample(self, sample: Any, source_label: str, is_demo: bool) -> None:
        now = time.time()
        try:
            self.auto_calibrator.update(sample)
        except Exception:
            pass
        new_row = None
        try:
            new_row = self.processor.process(sample)
        except Exception:
            new_row = None

        # StreamingFeatureProcessor emits full features every 0.5 s; retain latest computed
        # features on intermediate packets so HR/HRV/GSR do not flicker to None 90% of the time!
        row = new_row if isinstance(new_row, dict) and new_row else self.latest_features

        hr = row.get("hr_bpm") if row else None
        if hr is None:
            hr = getattr(sample, "fw_hr_bpm", None) or getattr(sample, "hr_bpm", None)
        rmssd = row.get("rmssd_ms") if row else None
        sdnn = row.get("sdnn_ms") if row else None
        temp_c = (row.get("skin_temp_c") if row and row.get("skin_temp_c") is not None else getattr(sample, "temp_c", None))
        if temp_c is not None:
            try:
                import math as _m
                if not _m.isfinite(float(temp_c)):
                    temp_c = None
            except Exception:
                temp_c = None
        gsr_uS = row.get("gsr_tonic") if row and row.get("gsr_tonic") is not None else getattr(sample, "gsr", None)
        gsr_phasic = row.get("gsr_phasic_per_min") if row else None
        lux = row.get("lux") if row and row.get("lux") is not None else getattr(sample, "lux", None)
        if lux is not None:
            try:
                import math as _m
                if not _m.isfinite(float(lux)):
                    lux = None
            except Exception:
                lux = None
        amb_temp = row.get("room_temp_c") if row and row.get("room_temp_c") is not None else getattr(sample, "room_temp_c", None)
        if amb_temp is not None:
            try:
                import math as _m
                if not _m.isfinite(float(amb_temp)):
                    amb_temp = None
            except Exception:
                amb_temp = None
        hum = row.get("humidity_pct") if row and row.get("humidity_pct") is not None else getattr(sample, "humidity_pct", None)
        if hum is not None:
            try:
                import math as _m
                if not _m.isfinite(float(hum)):
                    hum = None
            except Exception:
                hum = None
        imu_rms = row.get("motion_index") if row and row.get("motion_index") is not None else getattr(sample, "az_g", None)
        ppg_raw = getattr(sample, "ir", None)
        if ppg_raw is None or ppg_raw < 0:
            ppg_raw = getattr(sample, "analog_ppg_raw", None) or 0.0
        ppg_quality = row.get("ppg_quality") if row else None

        # Extract DC-removed filtered PPG AC sample for crisp live oscilloscope plotting
        ppg_wave_val = 0.0
        try:
            finger_ok = (float(ppg_raw) >= 5000.0) or (getattr(sample, "analog_ppg_raw", None) is not None and float(ppg_raw) > 0.0)
            if finger_ok:
                _, wf_y = self.processor.ppg_waveform(last_s=4.0)
                if wf_y is not None and len(wf_y) > 0:
                    ppg_wave_val = float(wf_y[-1])
        except Exception:
            ppg_wave_val = 0.0

        # Update Welford online engine ONLY when a fresh feature window arrived
        if isinstance(new_row, dict) and new_row:
            try:
                obs = {}
                if hr is not None and 35 <= float(hr) <= 210:
                    obs["hr_bpm"] = float(hr)
                if rmssd is not None and float(rmssd) > 0:
                    obs["rmssd_ms"] = float(rmssd)
                if temp_c is not None and 25.0 <= float(temp_c) <= 42.0:
                    obs["skin_temp_c"] = float(temp_c)
                if gsr_uS is not None:
                    obs["gsr_tonic"] = float(gsr_uS)
                if obs:
                    self.welford.update(obs)
            except Exception:
                pass

        with self._lock:
            self.connected = True
            self.last_packet_ts = now
            self.sample_count += 1
            if is_demo:
                self.provenance = "DEMO_SIMULATION"
                self.connection_detail = "DEMO SIMULATION · Synthetic Stream (No Hardware)"
            else:
                self.provenance = "LIVE_HARDWARE"
                self.connection_detail = f"ESP32-S3 Connected ({source_label} · {self.mode.baud} baud)"

            self.ppg_wave.append(float(ppg_wave_val))
            self.gsr_wave.append(float(gsr_uS) if gsr_uS is not None else 0.0)
            self.imu_wave.append(float(imu_rms) if imu_rms is not None else 0.0)

            snap = {
                "ts": now,
                "iso": datetime.now().isoformat(timespec="seconds"),
                "provenance": self.provenance,
                "hr_bpm": round(float(hr), 1) if hr is not None else None,
                "rmssd_ms": round(float(rmssd), 1) if rmssd is not None else None,
                "sdnn_ms": round(float(sdnn), 1) if sdnn is not None else None,
                "skin_temp_c": round(float(temp_c), 2) if temp_c is not None else None,
                "gsr_uS": round(float(gsr_uS), 2) if gsr_uS is not None else None,
                "gsr_phasic": round(float(gsr_phasic), 2) if gsr_phasic is not None else None,
                "ambient_lux": round(float(lux), 1) if lux is not None else None,
                "ambient_temp_c": round(float(amb_temp), 1) if amb_temp is not None else None,
                "humidity_pct": round(float(hum), 1) if hum is not None else None,
                "imu_rms": round(float(imu_rms), 3) if imu_rms is not None else None,
                "ppg_raw": float(ppg_raw),
                "ppg_quality": round(float(ppg_quality), 3) if ppg_quality is not None else None,
            }
            self.latest_sample = snap
            if isinstance(new_row, dict) and new_row:
                self.latest_features = new_row
            self.packet_log.append({"_ts": now, **snap})

            if self.calibrating and (now - self.calibration_started_ts >= self.calibration_duration_s):
                self.calibrating = False

    def _run_demo_loop(self) -> None:
        import math
        from src.data_models import SensorSample

        t0 = time.time()
        while not self._stop_event.is_set():
            now = time.time()
            t = now - t0
            hr = 74.0 + 2.5 * math.sin(2.0 * math.pi * t / 30.0)
            freq = hr / 60.0
            # Physiological arterial PPG with systolic peak + dicrotic notch
            phase = (t * freq) % 1.0
            ppg_val = (
                12000.0
                + 3800.0 * math.exp(-((phase - 0.18) ** 2) / 0.0025)
                + 1350.0 * math.exp(-((phase - 0.36) ** 2) / 0.005)
            )
            gsr_uS = 4.6 + 0.35 * math.sin(2.0 * math.pi * t / 25.0)
            temp_c = 36.42 + 0.04 * math.sin(2.0 * math.pi * t / 60.0)
            sample = SensorSample(
                timestamp_s=now,
                ms=int(t * 1000),
                ir=int(ppg_val),
                red=int(ppg_val * 0.92),
                ax_g=0.01 * math.sin(t),
                ay_g=0.01 * math.cos(t),
                az_g=1.0,
                gx_dps=0.0,
                gy_dps=0.0,
                gz_dps=0.0,
                temp_c=temp_c,
                gsr_raw=gsr_uS,
                lux=412.0,
                room_temp_c=23.8,
                humidity_pct=48.0,
                source="demo",
            )
            setattr(sample, "hr_bpm", hr)
            setattr(sample, "gsr", gsr_uS)
            self._ingest_sample(sample, "DEMO", is_demo=True)
            time.sleep(0.05)  # 20 Hz demo

    def _run_reader_loop(self, source_label: str) -> None:
        while not self._stop_event.is_set():
            reader = self._reader
            if reader is None:
                break
            try:
                has_new = reader.has_sample() if hasattr(reader, "has_sample") else True
                sample = reader.get_sample() if (has_new and hasattr(reader, "get_sample")) else None
                if sample is not None:
                    self._ingest_sample(sample, source_label, is_demo=False)
                else:
                    # 1.5s hardware watchdog check
                    with self._lock:
                        if self.last_packet_ts > 0 and (time.time() - self.last_packet_ts) > 1.5:
                            self.connected = False
                            self.provenance = "WATCHDOG_STALE"
                            self.connection_detail = f"ESP32-S3 Watchdog (>1.5s no packet on {source_label})"
                    time.sleep(0.01)
            except Exception:
                time.sleep(0.05)

    def start_calibration(self) -> Dict[str, Any]:
        with self._lock:
            self.calibrating = True
            self.calibration_started_ts = time.time()
        return {"ok": True, "duration_s": self.calibration_duration_s}

    def log_symptom(self, payload: SymptomLogRequest) -> Dict[str, Any]:
        with self._lock:
            logs = list(self.profile.get("symptom_logs") or [])
            entry = {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "mood": payload.mood,
                "pain_score": payload.pain_score,
                "fatigue_score": payload.fatigue_score,
                "cycle_day": payload.cycle_day,
                "notes": payload.notes,
            }
            logs.append(entry)
            self.profile["symptom_logs"] = logs[-200:]
            if payload.cycle_day is not None:
                self.profile["cycle_day"] = int(payload.cycle_day)
            GLOBAL_BRANCH_STORE.save_profile(self.active_branch, self.participant_id, self.profile)
        return {"ok": True, "entry": entry, "total_logs": len(logs)}

    def _measured_sample_rate(self) -> float:
        """Packets per second over the last 5 s of the real packet log. 0.0 when idle."""
        if not self.packet_log:
            return 0.0
        now = time.time()
        recent = [t for t in (p.get("_ts") for p in self.packet_log if isinstance(p, dict)) if t and now - t <= 5.0]
        if len(recent) < 2:
            return 0.0
        span = max(max(recent) - min(recent), 1e-6)
        return round((len(recent) - 1) / span, 1)

    def get_welford_summary(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        try:
            metrics = getattr(self.welford, "metrics", {}) or {}
            for k, st in metrics.items():
                out[k] = {
                    "n": int(getattr(st, "n", 0)),
                    "mean": round(float(getattr(st, "mean", 0.0)), 2),
                    "std": round(float(getattr(st, "std", 0.0)), 3),
                }
        except Exception:
            pass
        return out

    def _profile_fingerprint(self) -> str:
        keys = [f["key"] for f in FIELD_SCHEMA.get(self.active_branch, [])]
        return self.active_branch + "|" + json.dumps({k: self.profile.get(k) for k in keys}, sort_keys=True, default=str)

    def get_ai_assessment(self, force: bool = False) -> Dict[str, Any]:
        """Run the real disease-branch engine on the stored profile + live telemetry (cached ~5 min)."""
        with self._lock:
            fingerprint = self._profile_fingerprint()
            if (
                not force
                and self._ai_cache
                and self._ai_cache.get("_fingerprint") == fingerprint
                and (time.time() - self._ai_ts) < 300
            ):
                return {k: v for k, v in self._ai_cache.items() if not k.startswith("_")}
            profile = dict(self.profile)
            telemetry = dict(self.latest_sample)
            branch = self.active_branch
            history = [dict(self.latest_features)] if self.latest_features else None

        try:
            payload = run_assessment(branch, profile, telemetry, history)
        except Exception as exc:  # honest failure instead of fake numbers
            payload = {
                "status": "error",
                "branch": branch,
                "error": str(exc),
                "metrics": [],
                "missing_inputs": [f["key"] for f in FIELD_SCHEMA.get(branch, [])],
                "inputs_entered": 0,
                "inputs_total": len(FIELD_SCHEMA.get(branch, [])),
                "disclaimer": "ENDO-TWIN NEXUS · research prototype, not a medical device",
            }
        with self._lock:
            self._ai_cache = {**payload, "_fingerprint": fingerprint}
            self._ai_ts = time.time()
        return payload

    def update_profile(self, fields: Dict[str, Any], recalculate: bool = True) -> Dict[str, Any]:
        """Validate, clamp and persist only the clinical fields the engines actually read.

        Sending ``null``/``""`` for a schema key removes it, so a cleared lab is really cleared
        instead of silently keeping the old value.
        """
        schema_keys = {f["key"] for f in FIELD_SCHEMA.get(self.active_branch, [])}
        cleared = [k for k, v in (fields or {}).items() if k in schema_keys and (v is None or v == "")]
        clean = coerce_fields(self.active_branch, fields or {})
        if not clean and not cleared:
            return {"ok": False, "error": "No recognised clinical fields in payload."}
        with self._lock:
            for key in cleared:
                self.profile.pop(key, None)
            self.profile.update(clean)
            GLOBAL_BRANCH_STORE.save_profile(self.active_branch, self.participant_id, self.profile)
            self._ai_cache = {}
        out: Dict[str, Any] = {"ok": True, "saved": sorted(clean), "cleared": sorted(cleared)}
        if recalculate:
            out["assessment"] = self.get_ai_assessment(force=True)
        return out

    def get_research(self) -> Dict[str, Any]:
        """Mechanistic ODE trajectory, C-VoI triage artifact and symptom-log healing trend."""
        out: Dict[str, Any] = {
            "branch": self.active_branch,
            "welford": self.get_welford_summary(),
            "disclaimer": "ENDO-TWIN NEXUS · research prototype, not a medical device",
        }

        try:
            from src.disease_modules.hormonal_neural_ode import MechanisticHPOAxisODESimulator

            sim = MechanisticHPOAxisODESimulator().simulate_cycle(dict(self.profile))
            days = list(getattr(sim, "days", []) or [])
            step = max(1, len(days) // 30) if days else 1
            pick = lambda series: [round(float(v), 2) for v in (list(series or [])[::step][:30])]
            out["ode"] = {
                "status": "ok" if days else "unavailable",
                "days": [round(float(d), 1) for d in days[::step][:30]],
                "lh": pick(getattr(sim, "lh_concentration", [])),
                "fsh": pick(getattr(sim, "fsh_concentration", [])),
                "estradiol": pick(getattr(sim, "estradiol_concentration", [])),
                "note": "Educational mechanistic HPO-axis model — not a prediction or diagnosis.",
            }
        except Exception as exc:
            out["ode"] = {"status": "error", "error": str(exc)}

        try:
            artifact = Path(__file__).resolve().parents[2] / "models" / "trained" / "conformal_voi_triage.json"
            headline = []
            if artifact.exists():
                data = json.loads(artifact.read_text())
                if isinstance(data, dict):
                    for key, value in data.items():
                        if len(headline) >= 6:
                            break
                        if isinstance(value, (int, float, str)) and not isinstance(value, bool):
                            headline.append({"label": key.replace("_", " "), "value": value})
            out["voi"] = {
                "status": "ok" if headline else "unavailable",
                "source": "models/trained/conformal_voi_triage.json",
                "headline": headline,
            }
        except Exception as exc:
            out["voi"] = {"status": "error", "error": str(exc)}

        logs = [row for row in (self.profile.get("symptom_logs") or []) if row.get("pain_score") is not None]
        if len(logs) >= 3:
            ys = [float(row["pain_score"]) for row in logs]
            xs = list(range(len(ys)))
            mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
            denom = sum((x - mx) ** 2 for x in xs) or 1.0
            slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom
            direction = "improving" if slope < -0.25 else ("worsening" if slope > 0.25 else "stable")
            out["healing"] = {
                "status": "ok",
                "logs": len(ys),
                "pain_slope_per_log": round(slope, 2),
                "direction": direction,
                "note": "Linear trend over your own symptom log — descriptive, not a prognosis.",
            }
        else:
            out["healing"] = {
                "status": "insufficient_data",
                "logs": len(logs),
                "needed": 3,
                "note": "Log pain scores on at least 3 days to compute a trend.",
            }
        return out

    def _cached_ports(self) -> List[Dict[str, str]]:
        """Serial enumeration is a syscall walk — cache it instead of running it on every WS push."""
        now = time.time()
        if now - self._ports_ts > 5.0:
            self._ports_cache = scan_serial_ports()
            self._ports_ts = now
        return self._ports_cache

    def _cached_lan_url(self) -> str:
        now = time.time()
        if now - self._lan_ts > 30.0:
            self._lan_cache = f"http://{get_lan_ip()}:8765"
            self._lan_ts = now
        return self._lan_cache

    def get_state_snapshot(self) -> Dict[str, Any]:
        with self._lock:
            meta = get_branch_meta(self.active_branch)
            cal_elapsed = (
                min(self.calibration_duration_s, int(time.time() - self.calibration_started_ts))
                if self.calibrating
                else 0
            )
            return {
                "patient": {
                    "id": self.participant_id,
                    "name": self.patient_name,
                    "age": int(self.profile.get("age_years") or 26),
                    "bmi": round(float(self.profile.get("bmi") or 23.5), 1),
                    "cycle_day": int(self.profile.get("cycle_day") or 14),
                    "cycle_length": int(self.profile.get("cycle_length") or 28),
                },
                "branch": {
                    "id": self.active_branch,
                    "display_name": meta.display_name,
                    "icon": meta.icon,
                },
                "hardware": {
                    "connected": self.connected,
                    "mode": self.mode.mode,
                    "port": self.connection_port,
                    "provenance": self.provenance,
                    "detail": self.connection_detail,
                    "sample_count": self.sample_count,
                    "ports": self._cached_ports(),
                },
                "calibration": {
                    "active": self.calibrating,
                    "elapsed_s": cal_elapsed,
                    "duration_s": self.calibration_duration_s,
                },
                "telemetry": dict(self.latest_sample),
                "packet_log": list(self.packet_log)[-25:],
                "sample_rate_hz": self._measured_sample_rate(),
                "waves": {
                    "ppg": list(self.ppg_wave)[-80:],
                    "gsr": list(self.gsr_wave)[-80:],
                    "imu": list(self.imu_wave)[-80:],
                },
                "welford": self.get_welford_summary(),
                "ai": {k: v for k, v in (self._ai_cache or {}).items() if not k.startswith("_")},
                "cloud": {
                    "server_url": self.cloud_url,
                    "connected": self.cloud_connected,
                    "username": self.cloud_username,
                    "last_sync": self.cloud_last_sync,
                    "mobile_events_count": len(self.cloud_mobile_events),
                    "error": self.cloud_error,
                },
                "lan_url": self._cached_lan_url(),
            }

    def cloud_login(self, req: CloudLoginRequest) -> Dict[str, Any]:
        """Authenticate with the ENDO-TWIN Cloud Sync server (same account as Android Mobile App)."""
        from cloud_sync_server.client_sdk import CloudSyncClient, CloudSyncError

        server_url = (req.server_url or self.cloud_url).strip().rstrip("/")
        client = CloudSyncClient(base_url=server_url, timeout=15)
        try:
            if req.register:
                res = client.register(
                    username=req.username,
                    password=req.password,
                    role="patient",
                    display_name=req.display_name or self.patient_name,
                    baseline=self.get_welford_summary(),
                )
            else:
                res = client.login(username=req.username, password=req.password)
            with self._lock:
                self.cloud_url = server_url
                self.cloud_client = client
                self.cloud_username = req.username
                self.cloud_connected = True
                self.cloud_error = None
            sync_res = self.cloud_sync_now()
            return {"ok": True, "user": res.get("user", {}), "sync": sync_res}
        except CloudSyncError as exc:
            with self._lock:
                self.cloud_connected = False
                self.cloud_error = str(exc)
            return {"ok": False, "error": str(exc)}
        except Exception as exc:
            with self._lock:
                self.cloud_connected = False
                self.cloud_error = f"Offline / Cloud unreachable: {exc}"
            return {"ok": False, "error": self.cloud_error}

    def cloud_sync_now(self) -> Dict[str, Any]:
        """Two-way sync: push PC Welford baseline + telemetry, and pull mobile app events/summary."""
        client = self.cloud_client
        if client is None or not self.cloud_connected:
            return {"ok": False, "error": "Not logged into Cloud Sync"}
        try:
            # 1. Push PC self-learned Welford baseline
            welford_metrics = self.get_welford_summary()
            if welford_metrics:
                client.push_baseline(metrics=welford_metrics, source="pc_stitch_workstation")

            # 2. Push latest telemetry snapshot (if real hardware connected) + recent symptom logs
            events_to_push: List[Dict[str, Any]] = []
            with self._lock:
                if self.connected and self.provenance == "LIVE_HARDWARE" and self.latest_sample:
                    events_to_push.append(
                        {"event_type": "wearable_telemetry", "payload": dict(self.latest_sample)}
                    )
                for slog in (self.profile.get("symptom_logs") or [])[-5:]:
                    events_to_push.append({"event_type": "symptom_log", "payload": slog})
            if events_to_push:
                client.sync_events(events_to_push, source_device="pc_stitch_workstation")

            # 3. Pull mobile events & summary from cloud
            summary = client.get_summary()
            recent_events = summary.get("recent_events") or []
            with self._lock:
                self.cloud_mobile_events = recent_events
                self.cloud_last_sync = datetime.now().isoformat(timespec="seconds")
                self.cloud_error = None
            return {
                "ok": True,
                "last_sync": self.cloud_last_sync,
                "pulled_events": len(recent_events),
                "summary": summary,
            }
        except Exception as exc:
            with self._lock:
                self.cloud_error = f"Sync failed (offline?): {exc}"
            return {"ok": False, "error": self.cloud_error}

    def export_cp3_csv(self) -> bytes:
        buf = io.StringIO()
        fieldnames = [
            "iso", "provenance", "hr_bpm", "rmssd_ms", "sdnn_ms",
            "skin_temp_c", "gsr_uS", "gsr_phasic", "ambient_lux",
            "ambient_temp_c", "humidity_pct", "imu_rms", "ppg_raw",
        ]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        with self._lock:
            for row in self.packet_log:
                writer.writerow({k: row.get(k, "") for k in fieldnames})
        return buf.getvalue().encode("utf-8")

    def export_fhir_json(self) -> bytes:
        exporter = FHIRExporter()
        with self._lock:
            patient_dict = {
                "patient_id": self.participant_id,
                "name": self.patient_name,
                "age_years": self.profile.get("age_years", 26),
                "gender": "female",
            }
            vitals = dict(self.latest_sample)
        bundle = exporter.export_patient_bundle(
            patient_data=patient_dict,
            measurements=[vitals] if vitals else [],
        )
        return json.dumps(bundle, indent=2).encode("utf-8")

    def export_dossier_pdf(self) -> tuple[bytes, str]:
        gen = ClinicalDossierPDFGenerator()
        with self._lock:
            patient_data = {
                "patient_id": self.participant_id,
                "name": self.patient_name,
                "age": self.profile.get("age_years", 26),
                "bmi": self.profile.get("bmi", 23.5),
                "active_branch": self.active_branch,
                "provenance": self.provenance,
                "telemetry": dict(self.latest_sample),
            }
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            pdf_path = Path(tf.name)
        try:
            gen.generate_dossier(patient_data, str(pdf_path))
            data = pdf_path.read_bytes()
            sha = compute_dossier_hash(str(pdf_path))
        except Exception:
            # Fallback to deterministic JSON summary if PDF layout lacks optional fields
            data = json.dumps(patient_data, indent=2).encode("utf-8")
            sha = hashlib.sha256(data).hexdigest()
        finally:
            try:
                pdf_path.unlink(missing_ok=True)
            except Exception:
                pass
        return data, sha


def create_app(
    initial_mode: Optional[ModeConfig] = None,
    participant_id: Optional[str] = None,
    require_auth: Optional[bool] = None,
    auth_dir: Optional[Path] = None,
    invite_code: Optional[str] = None,
) -> FastAPI:
    """Create the FastAPI application serving the exact offline Stitch UI + live hardware + Cloud Sync bridge."""
    app = FastAPI(title="ENDO-TWIN NEXUS — Bio-Telemetry Workstation")
    hub = NexusTelemetryHub(initial_mode=initial_mode, participant_id=participant_id)
    app.state.hub = hub

    env_auth = os.environ.get("ENDO_TWIN_AUTH", "on").strip().lower()
    if require_auth is None:
        require_auth = env_auth not in ("0", "off", "false", "no")
    auth = AuthStore(data_dir=auth_dir, invite_code=invite_code) if require_auth else None
    sessions = SessionManager()
    app.state.auth = auth
    app.state.sessions = sessions
    public_api = {"/api/auth/login", "/api/auth/register", "/api/auth/me"}

    def _secure(request: Request) -> bool:
        return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"

    def _start_session(account, request: Request) -> JSONResponse:
        """Bind the workstation to one identity and hand back an HttpOnly cookie."""
        sessions.revoke_all()
        token = sessions.create(account)
        if account.role == "patient":
            with hub._lock:
                hub.participant_id = account.patient_id
                hub.profile = hub._load_isolated_profile()
                hub.patient_name = resolve_patient_name(hub.participant_id, hub.profile) or account.display_name
                hub.branch_twin = BranchSelfLearningTwin(hub.active_branch, hub.participant_id)
                hub.welford = PersonalAdaptiveModel(participant_id=hub.participant_id)
        response = JSONResponse({"ok": True, "user": account.public(), "state": hub.get_state_snapshot()})
        response.set_cookie(
            COOKIE_NAME,
            token,
            max_age=ABSOLUTE_TIMEOUT,
            httponly=True,
            samesite="strict",
            secure=_secure(request),
            path="/",
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    if require_auth:

        @app.middleware("http")
        async def security_gate(request: Request, call_next):
            path = request.url.path
            session = sessions.get(request.cookies.get(COOKIE_NAME))
            request.state.session = session
            if path == "/doctor" and (session is None or session.role != "doctor"):
                return RedirectResponse(url="/?login=1&role=doctor", status_code=303)
            if path.startswith("/api/") and path not in public_api:
                if session is None:
                    return JSONResponse({"ok": False, "error": "Authentication required."}, status_code=401)
                if path.startswith("/api/doctor") and session.role != "doctor":
                    return JSONResponse({"ok": False, "error": "Doctor role required."}, status_code=403)
            response = await call_next(request)
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("Referrer-Policy", "no-referrer")
            if path.startswith("/api/"):
                response.headers.setdefault("Cache-Control", "no-store")
            return response

    @app.post("/api/auth/register")
    async def api_auth_register(payload: Dict[str, Any], request: Request):
        if auth is None:
            return JSONResponse({"ok": False, "error": "Authentication is disabled on this workstation."}, status_code=503)
        if payload.get("consent") is not True:
            return JSONResponse(
                {"ok": False, "error": "Please accept the research-prototype notice to create an account."},
                status_code=400,
            )
        try:
            account = auth.register(
                username=str(payload.get("username") or ""),
                password=str(payload.get("password") or ""),
                role=str(payload.get("role") or "patient"),
                display_name=str(payload.get("display_name") or ""),
                invite=str(payload.get("invite") or ""),
                patient_id=str(payload.get("patient_id") or ""),
                require_invite=auth.count() > 0 or not is_loopback(request.client.host if request.client else ""),
            )
        except AuthError as exc:
            status = 409 if "already" in str(exc).lower() else 400
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=status)
        return _start_session(account, request)

    @app.post("/api/auth/login")
    async def api_auth_login(payload: Dict[str, Any], request: Request):
        if auth is None:
            return JSONResponse({"ok": False, "error": "Authentication is disabled on this workstation."}, status_code=503)
        try:
            account = auth.verify(str(payload.get("username") or ""), str(payload.get("password") or ""))
        except AuthError as exc:
            message = str(exc)
            return JSONResponse({"ok": False, "error": message}, status_code=429 if "Too many" in message else 401)
        return _start_session(account, request)

    @app.post("/api/auth/logout")
    async def api_auth_logout(request: Request):
        sessions.revoke(request.cookies.get(COOKIE_NAME))
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE_NAME, path="/")
        return response

    @app.get("/api/auth/me")
    async def api_auth_me(request: Request):
        session = getattr(request.state, "session", None) or sessions.get(request.cookies.get(COOKIE_NAME))
        if session is None:
            return JSONResponse({"authenticated": False, "user": None})
        return JSONResponse(
            {
                "authenticated": True,
                "user": {
                    "username": session.username,
                    "role": session.role,
                    "patient_id": session.patient_id,
                    "display_name": session.display_name,
                    "consent_at": session.consent_at,
                },
            }
        )

    @app.post("/api/auth/delete_account")
    async def api_auth_delete_account(payload: Dict[str, Any], request: Request):
        """Right to erasure: removes the account and this participant's clinical records."""
        session = getattr(request.state, "session", None)
        if auth is None or session is None:
            return JSONResponse({"ok": False, "error": "Authentication required."}, status_code=401)
        try:
            auth.verify(session.username, str(payload.get("password") or ""))
            account = auth.delete(session.username)
        except AuthError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        if account.patient_id:
            try:
                from src.personal_twin import profile_store

                profile_store.remove_profile(account.patient_id)
            except Exception:
                pass
            for branch in DiseaseBranchType:
                try:
                    raw = GLOBAL_BRANCH_STORE._load_branch_profiles_json(branch.value)
                    if raw.get("people", {}).pop(account.patient_id, None) is not None:
                        GLOBAL_BRANCH_STORE._save_branch_profiles_json(branch.value, raw)
                except Exception:
                    pass
        sessions.revoke_all()
        response = JSONResponse({"ok": True, "deleted": account.username, "participant_id": account.patient_id})
        response.delete_cookie(COOKIE_NAME, path="/")
        return response

    @app.post("/api/auth/password")
    async def api_auth_password(payload: Dict[str, Any], request: Request):
        session = getattr(request.state, "session", None)
        if auth is None or session is None:
            return JSONResponse({"ok": False, "error": "Authentication required."}, status_code=401)
        try:
            auth.set_password(
                session.username,
                str(payload.get("current_password") or ""),
                str(payload.get("new_password") or ""),
            )
        except AuthError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        sessions.revoke_all()
        response = JSONResponse({"ok": True, "message": "Password changed. Sign in again."})
        response.delete_cookie(COOKIE_NAME, path="/")
        return response

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    async def serve_index():
        return FileResponse(str(STATIC_DIR / "index.html"))

    @app.get("/doctor")
    async def serve_doctor():
        return FileResponse(str(STATIC_DIR / "doctor.html"))

    @app.get("/api/doctor/roster")
    async def api_doctor_roster():
        roster: List[Dict[str, Any]] = []
        for b in DiseaseBranchType:
            for pid in GLOBAL_BRANCH_STORE.list_patients(b.value):
                prof = GLOBAL_BRANCH_STORE.load_profile(b.value, pid) or {}
                roster.append(
                    {
                        "patient_id": pid,
                        "name": resolve_patient_name(pid, prof),
                        "branch": b.value,
                        "age": int(prof.get("age_years") or 26),
                        "bmi": round(float(prof.get("bmi") or 23.5), 1),
                        "source": "local_offline",
                    }
                )
        return JSONResponse({"patients": roster, "count": len(roster)})

    @app.post("/api/doctor/select")
    async def api_doctor_select(payload: Dict[str, Any]):
        pid = str(payload.get("patient_id") or "").strip()
        if pid:
            with hub._lock:
                hub.participant_id = pid
                hub.profile = hub._load_isolated_profile()
                hub.patient_name = resolve_patient_name(pid, hub.profile)
                hub.branch_twin = BranchSelfLearningTwin(hub.active_branch, pid)
                hub.welford = PersonalAdaptiveModel(participant_id=pid)
        return JSONResponse(hub.get_state_snapshot())

    @app.post("/api/patient/local_login")
    async def api_patient_local_login(payload: Dict[str, Any]):
        # Retired: identity used to be whatever the browser claimed. Use /api/auth/login.
        return JSONResponse(
            {"ok": False, "error": "Local login is retired. Use /api/auth/login with your account."},
            status_code=410,
        )

    @app.get("/self-learning")
    async def serve_self_learning_profiles():
        return FileResponse(str(STATIC_DIR / "self_learning_profiles.html"))

    @app.get("/self-learning/register")
    async def serve_self_learning_intake():
        return FileResponse(str(STATIC_DIR / "self_learning_intake.html"))

    @app.get("/self-learning/calibrate")
    async def serve_self_learning_calibrate():
        return FileResponse(str(STATIC_DIR / "self_learning_calibrate.html"))

    @app.get("/api/self_learning/profiles")
    async def api_sl_profiles():
        from src.personal_twin import profile_store

        active_id = profile_store.get_active_participant() or hub.participant_id
        raw_profiles = profile_store.list_profiles() or []
        enriched: List[Dict[str, Any]] = []
        for p in raw_profiles:
            pid = str(p.get("participant_id") or p.get("patient_id") or "")
            if not pid:
                continue
            learning = profile_store.get_learning(pid) or {}
            enriched.append(
                {
                    "participant_id": pid,
                    "name": profile_store.resolve_patient_name(pid, p),
                    "age_years": p.get("age_years") or p.get("age") or "--",
                    "sex": p.get("sex") or p.get("biological_sex") or "Female",
                    "bmi": p.get("bmi") or "--",
                    "branch": p.get("disease_branch") or p.get("branch") or "pcos",
                    "cycle_regularity": p.get("cycle_regularity") or "Unknown",
                    "cycle_length": p.get("cycle_length") or 28,
                    "cloud_username": p.get("cloud_username") or "",
                    "active": pid == active_id,
                    "learning": learning,
                }
            )
        by_branch: Dict[str, int] = {}
        validated = 0
        total_samples = 0
        for e in enriched:
            b = str(e.get("branch") or "pcos")
            by_branch[b] = by_branch.get(b, 0) + 1
            n_samples = int((e.get("learning") or {}).get("samples") or 0)
            total_samples += n_samples
            if n_samples > 0:
                validated += 1

        hw = hub.get_state_snapshot().get("hardware", {})
        stats = {
            "profiles": len(enriched),
            "by_branch": by_branch,
            "baseline_validated": validated,
            "baseline_pending": len(enriched) - validated,
            "telemetry_samples": total_samples,
            "hardware": {
                "connected": bool(hw.get("connected")),
                "mode": hw.get("mode") or "disconnected",
                "port": hw.get("port") or "",
                "provenance": hw.get("provenance") or "DISCONNECTED",
                "detail": hw.get("detail") or "",
                "sample_rate_hz": hub._measured_sample_rate(),
                "sample_count": int(hw.get("sample_count") or 0),
            },
            "storage": {
                "engine": "JSON (plaintext on disk)",
                "account_store_encrypted": True,
                "account_store_cipher": "AES-GCM",
            },
        }
        return JSONResponse(
            {"active_participant_id": active_id, "profiles": enriched, "count": len(enriched), "stats": stats}
        )

    @app.post("/api/self_learning/register")
    async def api_sl_register(payload: Dict[str, Any]):
        from src.personal_twin import profile_store

        name = str(payload.get("name") or "").strip() or "Subject"
        raw_pid = str(payload.get("participant_id") or "").strip().lstrip("#")
        pid = raw_pid or f"PT-{int(time.time()) % 100000:05d}"
        branch = str(payload.get("branch") or "pcos").strip().lower()
        alias_map = {
            "pcos": "pcos",
            "endometriosis": "endometriosis",
            "endo": "endometriosis",
            "diabetes": "diabetes",
            "t2d": "diabetes",
            "pots": "autonomic_pots",
            "autonomic_pots": "autonomic_pots",
            "thyroid": "thyroid",
        }
        branch = alias_map.get(branch, "pcos")

        weight_kg = float(payload.get("weight_kg") or 60.0)
        if payload.get("height_ft") is not None:
            height_ft = float(payload.get("height_ft") or 5.0)
            height_in = float(payload.get("height_in") or 4.0)
            height_cm = round((height_ft * 12.0 + height_in) * 2.54, 1)
        else:
            height_cm = float(payload.get("height_cm") or 162.6)
            total_in = height_cm / 2.54
            height_ft = float(int(total_in // 12))
            height_in = round(total_in % 12.0, 1)
        bmi = round(weight_kg / ((height_cm / 100.0) ** 2), 1) if height_cm > 50 else 22.0

        profile: Dict[str, Any] = {
            "participant_id": pid,
            "patient_id": pid,
            "name": name,
            "full_name": name,
            "alias": str(payload.get("alias") or "").strip(),
            "age_years": int(float(payload.get("age_years") or 25)),
            "sex": str(payload.get("sex") or "Female"),
            "weight_kg": weight_kg,
            "height_ft": height_ft,
            "height_in": height_in,
            "height_cm": height_cm,
            "bmi": bmi,
            "disease_branch": branch,
            "sensor_location": str(payload.get("sensor_location") or "Wrist"),
            "fitzpatrick_type": str(payload.get("fitzpatrick_type") or "Type III"),
            "fitness_tier": str(payload.get("fitness_tier") or "Moderate"),
            "clinical_pcos_status": str(payload.get("clinical_pcos_status") or "Unknown"),
            "step_goal": int(float(payload.get("step_goal") or 8000)),
            "sleep_goal": float(payload.get("sleep_goal_h") or 8.0),
            "actual_sleep_h": float(payload.get("actual_sleep_h") or 7.0),
            "cycle_regularity": str(payload.get("cycle_regularity") or "Regular"),
            "cycle_length": int(float(payload.get("cycle_length") or 28)),
            "period_duration_days": int(float(payload.get("period_duration_days") or 5)),
            "days_since_last_period": int(float(payload.get("days_since_last_period") or 14)),
            "last_period_date": str(payload.get("last_period_date") or ""),
            "years_post_menarche": int(float(payload.get("years_post_menarche") or 10)),
            "hirsutism": bool(payload.get("hirsutism", False)),
            "weight_gain": bool(payload.get("weight_gain", False)),
            "hair_loss": bool(payload.get("hair_loss", False)),
            "skin_darkening": bool(payload.get("skin_darkening", False)),
            "acne": bool(payload.get("acne", False)),
            "fast_food": bool(payload.get("fast_food", False)),
            "regular_exercise": bool(payload.get("regular_exercise", False)),
            "pelvic_pain": bool(payload.get("pelvic_pain", False)),
            "orthostatic_dizziness": bool(payload.get("orthostatic_dizziness", False)),
            "cold_intolerance": bool(payload.get("cold_intolerance", False)),
            "bp_systolic": payload.get("bp_systolic"),
            "bp_diastolic": payload.get("bp_diastolic"),
            "resting_hr_bpm": payload.get("resting_hr_bpm"),
            "fasting_glucose_mg_dl": payload.get("fasting_glucose_mg_dl"),
            "hba1c_pct": payload.get("hba1c_pct"),
            "amh_ng_ml": payload.get("amh_ng_ml"),
            "lh_fsh_ratio": payload.get("lh_fsh_ratio"),
            "tsh_miu_l": payload.get("tsh_miu_l"),
            "afc": payload.get("afc"),
            "known_conditions": str(payload.get("known_conditions") or "").strip(),
            "medications": str(payload.get("medications") or "").strip(),
            "cloud_username": str(payload.get("cloud_username") or "").strip(),
        }

        # 1. Save to exact existing Personal Twin profile_store & isolated branch store
        profile_store.save_profile(profile, set_active=True)
        profile_store.record_self_learning_selection(pid)
        GLOBAL_BRANCH_STORE.save_profile(branch, pid, profile)

        with hub._lock:
            hub.participant_id = pid
            hub.active_branch = branch
            hub.profile = profile
            hub.patient_name = name
            hub.branch_twin = BranchSelfLearningTwin(branch, pid)
            hub.welford = PersonalAdaptiveModel(participant_id=pid)

        # 2. Optional Cloud Sync registration & doctor linking (same as previous onboarding Tab 5)
        cloud_result: Dict[str, Any] = {"linked": False}
        cloud_user = str(payload.get("cloud_username") or "").strip()
        cloud_pass = str(payload.get("cloud_password") or "")
        cloud_url = str(payload.get("cloud_url") or hub.cloud_url).strip().rstrip("/")
        doctor_user = str(payload.get("doctor_username") or "").strip() or None
        if cloud_user and cloud_pass:
            from cloud_sync_server.client_sdk import CloudSyncClient, CloudSyncError

            client = CloudSyncClient(base_url=cloud_url, timeout=15)
            try:
                res = client.register(
                    username=cloud_user,
                    password=cloud_pass,
                    role="patient",
                    display_name=name,
                    doctor_username=doctor_user,
                    baseline=hub.get_welford_summary(),
                )
                with hub._lock:
                    hub.cloud_url = cloud_url
                    hub.cloud_client = client
                    hub.cloud_username = cloud_user
                    hub.cloud_connected = True
                    hub.cloud_error = None
                cloud_result = {"linked": True, "user": res.get("user", {})}
            except CloudSyncError as exc:
                cloud_result = {"linked": False, "error": str(exc)}
            except Exception as exc:
                cloud_result = {"linked": False, "error": f"Saved locally; cloud unreachable: {exc}"}

        return JSONResponse({"ok": True, "profile": profile, "cloud": cloud_result})

    @app.post("/api/self_learning/select")
    async def api_sl_select(payload: Dict[str, Any]):
        from src.personal_twin import profile_store

        pid = str(payload.get("participant_id") or "").strip().lstrip("#")
        if not pid:
            return JSONResponse({"ok": False, "error": "Missing participant_id"}, status_code=400)
        profile_store.select_participant(pid)
        profile_store.record_self_learning_selection(pid)
        prof = profile_store.get_profile(pid) or {}
        branch = str(prof.get("disease_branch") or hub.active_branch)
        with hub._lock:
            hub.participant_id = pid
            hub.active_branch = branch
            hub.profile = prof or hub._load_isolated_profile()
            hub.patient_name = profile_store.resolve_patient_name(pid, hub.profile)
            hub.branch_twin = BranchSelfLearningTwin(branch, pid)
            hub.welford = PersonalAdaptiveModel(participant_id=pid)
        return JSONResponse({"ok": True, "active_participant_id": pid, "state": hub.get_state_snapshot()})

    @app.post("/api/self_learning/calibrate_step")
    async def api_sl_calibrate_step(payload: Dict[str, Any]):
        step = str(payload.get("step") or "baseline")
        hw_cmd_sent = False
        if step == "ppg":
            hub.auto_calibrator.reset()
            hub.start_calibration()
            if hub._reader is not None and hasattr(hub._reader, "write_command"):
                try:
                    hub._reader.write_command("CAL_PPG\n")
                    hw_cmd_sent = True
                except Exception:
                    pass
        elif step in ("gsr", "temp", "imu", "baseline"):
            hub.start_calibration()

        try:
            snap = hub.auto_calibrator.snapshot()
            cal_info = {
                "is_ready": bool(hub.auto_calibrator.is_ready),
                "ready_fraction": round(float(hub.auto_calibrator.ready_fraction), 3),
                "status": str(hub.auto_calibrator.status),
                "hardware_connected": bool(hub.connected),
                "provenance": hub.provenance,
                "hw_cmd_sent": hw_cmd_sent,
                "channels": {k: str(v) for k, v in (snap or {}).items()} if isinstance(snap, dict) else {},
            }
        except Exception as exc:
            cal_info = {"is_ready": False, "status": f"calibrator_error: {exc}", "hardware_connected": bool(hub.connected)}

        sync_res = hub.cloud_sync_now() if hub.cloud_connected else {"ok": False, "detail": "local_only"}
        return JSONResponse(
            {
                "ok": True,
                "step": step,
                "participant_id": hub.participant_id,
                "calibration": cal_info,
                "welford": hub.get_welford_summary(),
                "cloud_sync": sync_res,
            }
        )

    @app.post("/api/doctor/cloud_login")
    async def api_doctor_cloud_login(req: CloudLoginRequest):
        from cloud_sync_server.client_sdk import CloudSyncClient, CloudSyncError

        server_url = (req.server_url or hub.cloud_url).strip().rstrip("/")
        client = CloudSyncClient(base_url=server_url, timeout=15)
        try:
            if req.register:
                res = client.register(
                    username=req.username,
                    password=req.password,
                    role="doctor",
                    display_name=req.display_name or req.username,
                )
            else:
                res = client.login(username=req.username, password=req.password)
            pts = client.list_doctor_patients().get("patients", [])
            return JSONResponse({"ok": True, "user": res.get("user", {}), "patients": pts})
        except CloudSyncError as exc:
            return JSONResponse({"ok": False, "error": str(exc)})
        except Exception as exc:
            return JSONResponse({"ok": False, "error": f"Offline / Cloud unreachable: {exc}"})

    @app.get("/api/state")
    async def api_state():
        return JSONResponse(hub.get_state_snapshot())

    @app.get("/api/ai/features")
    async def api_ai_features():
        branch = hub.active_branch
        return JSONResponse(
            {
                "branch": branch,
                "fields": FIELD_SCHEMA.get(branch, []),
                "values": {f["key"]: hub.profile.get(f["key"]) for f in FIELD_SCHEMA.get(branch, [])},
            }
        )

    @app.get("/api/ai/assessment")
    async def api_ai_assessment(force: int = 0):
        return JSONResponse(await asyncio.to_thread(hub.get_ai_assessment, bool(force)))

    @app.post("/api/profile")
    async def api_profile(req: ProfileUpdateRequest):
        return JSONResponse(await asyncio.to_thread(hub.update_profile, req.fields, req.recalculate))

    @app.get("/api/ai/research")
    async def api_ai_research():
        return JSONResponse(await asyncio.to_thread(hub.get_research))

    @app.post("/api/branch")
    async def api_branch(req: BranchSwitchRequest):
        return JSONResponse(hub.switch_branch(req.branch))

    @app.get("/api/wearable/ports")
    async def api_ports():
        return JSONResponse(
            {
                "ports": hub._cached_ports(),
                "ble_available": BLEReader.is_available(),
                "ble_default": "ENDO-TWIN-BLE",
            }
        )

    @app.get("/api/wearable/ble/scan")
    async def api_ble_scan(timeout: float = 4.0):
        if not BLEReader.is_available():
            return JSONResponse({"ok": False, "devices": [], "error": "Python 'bleak' package is not installed."})
        try:
            devices = await asyncio.to_thread(BLEReader.scan_devices, max(1.0, min(10.0, float(timeout))))
            return JSONResponse({"ok": True, "devices": devices, "count": len(devices)})
        except Exception as exc:
            return JSONResponse({"ok": False, "devices": [], "error": f"BLE scan failed (ensure PC Bluetooth is ON): {exc}"})

    @app.post("/api/wearable/connect")
    async def api_connect(req: ConnectRequest):
        hub.start_stream(
            ModeConfig(
                mode=req.mode,
                port=req.port,
                host=req.host,
                tcp_port=req.tcp_port,
                baud=req.baud,
                ble_device=req.ble_device,
            )
        )
        state = hub.get_state_snapshot()
        ok = req.mode == "disconnect" or state["hardware"]["provenance"] != "DISCONNECTED"
        return JSONResponse({"ok": ok, "mode": req.mode, "state": state})

    @app.post("/api/calibrate/start")
    async def api_calibrate():
        return JSONResponse(hub.start_calibration())

    @app.post("/api/symptoms")
    async def api_symptoms(req: SymptomLogRequest):
        return JSONResponse(hub.log_symptom(req))

    @app.get("/api/cloud/status")
    async def api_cloud_status():
        st = hub.get_state_snapshot()
        return JSONResponse(st["cloud"])

    @app.post("/api/cloud/login")
    async def api_cloud_login(req: CloudLoginRequest):
        return JSONResponse(hub.cloud_login(req))

    @app.post("/api/cloud/sync")
    async def api_cloud_sync():
        return JSONResponse(hub.cloud_sync_now())

    @app.get("/api/export/cp3")
    async def api_export_cp3():
        csv_bytes = hub.export_cp3_csv()
        fname = f"endotwin_cp3_{hub.participant_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return Response(
            content=csv_bytes,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    @app.get("/api/export/fhir")
    async def api_export_fhir():
        fhir_bytes = hub.export_fhir_json()
        fname = f"endotwin_fhir_r4_{hub.participant_id}.json"
        return Response(
            content=fhir_bytes,
            media_type="application/fhir+json",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    @app.get("/api/export/dossier")
    async def api_export_dossier():
        pdf_bytes, sha = hub.export_dossier_pdf()
        is_pdf = pdf_bytes.startswith(b"%PDF")
        ext = "pdf" if is_pdf else "json"
        mime = "application/pdf" if is_pdf else "application/json"
        fname = f"endotwin_dossier_{hub.participant_id}_{sha[:10]}.{ext}"
        return Response(
            content=pdf_bytes,
            media_type=mime,
            headers={
                "Content-Disposition": f'attachment; filename="{fname}"',
                "X-Dossier-SHA256": sha,
            },
        )

    @app.websocket("/ws/telemetry")
    async def ws_telemetry(ws: WebSocket):
        if require_auth and sessions.get(ws.cookies.get(COOKIE_NAME)) is None:
            await ws.accept()
            await ws.close(code=4401)  # the browser needs the frame to stop reconnecting
            return
        await ws.accept()
        try:
            while True:
                await ws.send_json(hub.get_state_snapshot())
                await asyncio.sleep(0.15)  # ~6.6 Hz live UI push
        except WebSocketDisconnect:
            pass
        except Exception:
            pass

    return app
