from __future__ import annotations

import math
import time

import numpy as np
import pytest

from src.core.raw_calibration import RawAutoCalibrator
from src.data_models import SensorSample
from src.serial_io.packet_parser import PacketParser, xor_crc_ascii
from src.signal_processing.analog_ppg import AnalogPPGProcessor
from src.disease_modules.pcos_complications import PCOSComplicationContextEngine


def _sample(**kw):
    data = dict(
        timestamp_s=time.time(), ms=1, ir=-1, red=-1,
        ax_g=0.01, ay_g=-0.01, az_g=1.01,
        gx_dps=0.2, gy_dps=-0.1, gz_dps=0.1,
        temp_c=float("nan"), gsr_raw=1600, lux=120.0,
        analog_ppg_raw=2048.0, room_temp_c=29.0,
        humidity_pct=45.0, pressure_hpa=1008.0,
    )
    data.update(kw)
    return SensorSample(**data)


def test_cp3_packet_parser_round_trip():
    payload = "$CP3,123,2050,1600,0.01,-0.01,1.01,0.2,-0.1,0.1,36.5,29.0,45.0,1008.0,120.0,0"
    line = f"{payload},{xor_crc_ascii(payload):02X}"
    sample = PacketParser(require_crc=True).parse(line)
    assert sample.analog_ppg_raw == 2050.0
    assert sample.gsr_raw == 1600
    assert sample.room_temp_c == 29.0


def test_calibrator_ready_and_transform():
    cal = RawAutoCalibrator(warmup_s=0.0, min_samples=20)
    for i in range(60):
        cal.update(_sample(ms=i, analog_ppg_raw=2048 + 3 * math.sin(i / 5), gsr_raw=1600 + (i % 3)))
    assert cal.ready_fraction >= 0.75
    z = cal.transform_value("analog_ppg_raw", 2050)
    assert z is not None and abs(float(z)) < 3.0


def test_analog_ppg_has_bounded_quality_and_hr():
    p = AnalogPPGProcessor(fs_hz=20)
    start = time.time()
    for i in range(20 * 25):
        t = i / 20.0
        pulse = 2048 + 500 * math.sin(2 * math.pi * 1.2 * t)
        p.add_sample(start + t, pulse)
    f = p.features(motion_index=0.0)
    assert f["hr_bpm"] is None or 60 <= f["hr_bpm"] <= 90
    assert 0.0 <= f["ppg_quality"] <= 1.0


def test_complications_are_context_not_probability():
    engine = PCOSComplicationContextEngine()
    rows = engine.evaluate({"age_years": 25, "bmi": 24.0}, None)
    assert rows
    assert all("probability" not in str(r).lower() for r in rows)


def test_cp3_max30102_18_fields_round_trip():
    # Format: $CP3,ms,ir,red,gsr,ax,ay,az,gx,gy,gz,skinT,roomT,hum,press,lux,status
    payload = "$CP3,54321,112500,98400,1450,0.02,-0.03,0.99,0.1,-0.2,0.05,34.20,23.50,58.2,1012.3,150.0,0"
    line = f"{payload},{xor_crc_ascii(payload):02X}"
    sample = PacketParser(require_crc=True).parse(line)
    assert sample.ir == 112500
    assert sample.red == 98400
    assert sample.analog_ppg_raw is None
    assert sample.ppg_mode == "digital_max30102"
    assert sample.gsr_raw == 1450
    assert sample.room_temp_c == 23.50
    assert sample.humidity_pct == 58.2
    assert sample.pressure_hpa == 1012.3


def test_cp3_max30102_17_fields_digital_detection():
    # If field 2 has high value (>4095), it is detected as digital MAX30102 IR
    payload = "$CP3,54321,118000,1450,0.02,-0.03,0.99,0.1,-0.2,0.05,34.20,23.50,58.2,1012.3,150.0,0"
    line = f"{payload},{xor_crc_ascii(payload):02X}"
    sample = PacketParser(require_crc=True).parse(line)
    assert sample.ir == 118000
    assert sample.red == 118000
    assert sample.analog_ppg_raw is None
    assert sample.ppg_mode == "digital_max30102"


def _synth_max30102(hr_bpm: float, fs: float = 20.0, dur: float = 20.0,
                    resp_amp: float = 2.0, resp_hz: float = 0.25,
                    alt_mod: float = 0.25, notch: float = 0.3,
                    jitter: float = 0.0, spike: bool = False):
    rng = np.random.default_rng(123)
    n = int(fs * dur)
    t = np.arange(n) / fs
    if jitter > 0:
        t = np.maximum.accumulate(t + rng.uniform(-jitter, jitter, size=n))
    f = hr_bpm / 60.0
    cardiac = np.sin(2 * np.pi * f * t) + notch * np.sin(4 * np.pi * f * t - 0.8)
    mod = 1.0 + alt_mod * np.sin(np.pi * f * t)
    resp = resp_amp * np.sin(2 * np.pi * resp_hz * t)
    ir = 100000.0 + 1200.0 * (cardiac * mod + resp) + rng.normal(0, 50, size=n)
    red = 90000.0 + 900.0 * (cardiac * mod + resp) + rng.normal(0, 40, size=n)
    if spike:
        ir[n // 2] += 18000.0
    return t, ir, red


def test_ppg_adapts_to_20hz_stream_even_with_50hz_default():
    from src.signal_processing.ppg import PPGProcessor

    t, ir, red = _synth_max30102(90.0, fs=20.0, resp_amp=2.0, alt_mod=0.20)
    p = PPGProcessor(fs_hz=50.0)  # default PPG_FS_HZ mismatch vs 20 Hz wearable
    for ti, iri, redi in zip(t, ir, red):
        p.add_sample(float(ti), int(iri), int(redi))
    f = p.features(motion_index=0.0)
    assert f["hr_bpm"] is not None
    assert abs(f["hr_bpm"] - 90.0) <= 4.0


def test_ppg_rejects_half_rate_subharmonic_lock():
    from src.signal_processing.ppg import PPGProcessor

    # 86 BPM with strong 0.72 Hz (~43 BPM) drift and 2-beat alternans must not lock to ~43 BPM
    t, ir, red = _synth_max30102(86.0, fs=20.0, resp_amp=2.5, resp_hz=0.72, alt_mod=0.35)
    p = PPGProcessor(fs_hz=20.0)
    for ti, iri, redi in zip(t, ir, red):
        p.add_sample(float(ti), int(iri), int(redi))
    f = p.features(motion_index=0.0)
    assert f["hr_bpm"] is not None
    assert abs(f["hr_bpm"] - 86.0) <= 4.0


def test_ppg_handles_jitter_motion_spike_and_no_finger_honestly():
    from src.signal_processing.ppg import PPGProcessor

    t, ir, red = _synth_max30102(80.0, fs=14.0, jitter=0.008, spike=True)
    p = PPGProcessor(fs_hz=20.0)
    for ti, iri, redi in zip(t, ir, red):
        p.add_sample(float(ti), int(iri), int(redi))
    f = p.features(motion_index=0.0)
    assert f["hr_bpm"] is not None
    assert abs(f["hr_bpm"] - 80.0) <= 4.0

    # No finger present -> must return None (never fabricate HR)
    p_empty = PPGProcessor(fs_hz=20.0)
    for i in range(300):
        p_empty.add_sample(i / 20.0, 1200, 1100)
    f_empty = p_empty.features(motion_index=0.0)
    assert f_empty["hr_bpm"] is None
    assert f_empty["ppg_quality"] == 0.0


def test_max30102_inverted_low_pi_dicrotic_notch_accuracy():
    """Real reflective MAX30102 PPG (negative systolic drop, 0.25% PI, strong dicrotic notch) must lock accurately."""
    from src.signal_processing.ppg import PPGProcessor

    rng = np.random.default_rng(77)
    for target_hr in (62.0, 74.0, 96.0, 132.0):
        fs = 40.0
        n = int(fs * 14.0)
        t = np.arange(n) / fs
        phase = (t * target_hr / 60.0) % 1.0
        # Real reflective MAX30102: arterial systole DECREASES IR, strong dicrotic notch at phase 0.42
        pulse = np.exp(-((phase - 0.18) ** 2) / 0.0022) + 0.50 * np.exp(-((phase - 0.42) ** 2) / 0.0065)
        resp = 900.0 * np.sin(2.0 * np.pi * 0.25 * t)
        ir = 110000.0 - 260.0 * pulse + resp + rng.normal(0.0, 10.0, size=n)
        red = 98000.0 - 180.0 * pulse + 0.8 * resp + rng.normal(0.0, 10.0, size=n)

        p = PPGProcessor(fs_hz=50.0)
        for ti, iri, redi in zip(t, ir, red):
            p.add_sample(float(ti), int(iri), int(redi))
        feats = p.features(motion_index=0.0)
        assert feats["hr_bpm"] is not None, f"Failed to lock HR at {target_hr} BPM (q={feats['ppg_quality']})"
        assert abs(feats["hr_bpm"] - target_hr) <= 3.0, (
            f"Inaccurate HR for {target_hr} BPM: got {feats['hr_bpm']}"
        )
        assert feats["ppg_quality"] >= 0.45


def test_ble_ac_centered_packet_and_finger_off_honesty():
    """Verify V11 29-byte BLE AC-centered PPG flags and strict zeroing when finger is lifted."""
    import struct
    from src.serial_io.ble_reader import (
        FLAG_FINGER_PRESENT,
        FLAG_MPU_OK,
        FLAG_PPG_AC_CENTER,
        FLAG_PPG_HR_LOCKED,
        telemetry_to_sensor_sample,
        unpack_nexus_packet,
    )

    flags_on = FLAG_MPU_OK | FLAG_FINGER_PRESENT | FLAG_PPG_AC_CENTER | FLAG_PPG_HR_LOCKED
    pkt_on = struct.pack(
        "<IHHhhHHHhhhBHH",
        25000, 32768 + 640, 1200, 3645, 2400, 5000, 10132, 120, 0, 0, 981, 74, 811, flags_on
    )
    telem = unpack_nexus_packet(pkt_on)
    assert telem.finger_present is True
    assert telem.is_ac_centered is True
    assert telem.hr_locked is True
    sample = telemetry_to_sensor_sample(telem)
    assert sample.ir == 32768 + 640
    assert getattr(sample, "fw_hr_bpm", None) == 74.0
    assert sample.status == 0

    # Finger lifted -> must zero out PPG & mark finger absent
    pkt_off = struct.pack(
        "<IHHhhHHHhhhBHH",
        25040, 0, 1200, 3645, 2400, 5000, 10132, 120, 0, 0, 981, 0, 0, FLAG_MPU_OK
    )
    telem_off = unpack_nexus_packet(pkt_off)
    assert telem_off.finger_present is False
    sample_off = telemetry_to_sensor_sample(telem_off)
    assert sample_off.ir == 0
    assert sample_off.analog_ppg_raw is None
    assert (sample_off.status & 0x01) != 0


def test_stitch_hub_retains_ppg_hr_and_uses_filtered_wave():
    """Verify Stitch NexusTelemetryHub does not wipe HR between 0.5s feature emits and plots filtered PPG."""
    from desktop.stitch_ui.backend import NexusTelemetryHub
    from desktop.workstation_runtime import ModeConfig

    hub = NexusTelemetryHub(initial_mode=ModeConfig(mode="disconnect"), participant_id="TEST-PPG-HUB")
    try:
        t0 = 1700000000.0
        fs = 40.0
        hr_target = 78.0
        for i in range(int(fs * 12.0)):
            ti = i / fs
            phase = (ti * hr_target / 60.0) % 1.0
            pulse = math.exp(-((phase - 0.18) ** 2) / 0.0022) + 0.4 * math.exp(-((phase - 0.42) ** 2) / 0.0065)
            ir = int(115000.0 - 450.0 * pulse)
            red = int(102000.0 - 320.0 * pulse)
            s = SensorSample(
                timestamp_s=t0 + ti,
                ms=int(ti * 1000),
                ir=ir,
                red=red,
                ax_g=0.0, ay_g=0.0, az_g=1.0,
                gx_dps=0.0, gy_dps=0.0, gz_dps=0.0,
                temp_c=35.4,
                gsr_raw=1400,
                lux=100.0,
                status=0,
                source="serial-wearable-max30102",
            )
            hub._ingest_sample(s, "/dev/ttyACM0", is_demo=False)

        snap = hub.get_state_snapshot()
        tel = snap["telemetry"]
        assert tel["hr_bpm"] is not None, "Stitch hub wiped hr_bpm to None on intermediate packet!"
        assert abs(tel["hr_bpm"] - hr_target) <= 3.5
        # Waveform must be DC-removed (centered near 0, not raw 115,000!)
        wave = snap["waves"]["ppg"]
        assert len(wave) >= 20
        assert max(abs(v) for v in wave) < 5000.0
    finally:
        hub.stop_stream()


def test_pc_ble_reader_target_parsing_standard_hr_and_env_packet():
    """Verify BLEReader target parsing, SIG 0x2A37 HR fallback, and 29-byte environmental decoding."""
    import struct
    from src.serial_io.ble_reader import (
        BLEReader,
        FLAG_ENV_OK,
        FLAG_FINGER_PRESENT,
        FLAG_LIGHT_OK,
        FLAG_MPU_OK,
        FLAG_PPG_AC_CENTER,
        FLAG_PPG_HR_LOCKED,
        telemetry_to_sensor_sample,
        unpack_nexus_packet,
        unpack_standard_hr_packet,
    )

    assert BLEReader.is_available() is True
    assert BLEReader.parse_target("ENDO-TWIN-BLE (AA:BB:CC:DD:EE:FF) [-55 dBm]") == "AA:BB:CC:DD:EE:FF"
    assert BLEReader.parse_target("ENDO-TWIN-BLE") == "ENDO-TWIN-BLE"
    assert BLEReader.parse_target("   ") == "ENDO-TWIN-BLE"

    # Standard BLE SIG Heart Rate Measurement (0x2A37): 8-bit HR + RR interval
    hr_sample = telemetry_to_sensor_sample(unpack_standard_hr_packet(bytes([0x10, 76, 0x30, 0x03])))
    assert getattr(hr_sample, "fw_hr_bpm", None) == 76.0
    assert getattr(hr_sample, "fw_hr_locked", False) is True
    assert getattr(hr_sample, "fw_rr_ms", None) is not None
    assert 790.0 <= hr_sample.fw_rr_ms <= 800.0

    # 29-byte NexusPacket with ENV OK but LIGHT not OK -> lux must remain NaN
    flags = FLAG_MPU_OK | FLAG_FINGER_PRESENT | FLAG_ENV_OK | FLAG_PPG_AC_CENTER | FLAG_PPG_HR_LOCKED
    pkt = struct.pack(
        "<IHHhhHHHhhhBHH",
        42000, 32768 + 520, 1420, 3625, 2410, 5240, 10125, 0, 10, -20, 981, 74, 811, flags
    )
    telem = unpack_nexus_packet(pkt)
    sample = telemetry_to_sensor_sample(telem)
    assert abs(sample.room_temp_c - 24.10) < 1e-6
    assert abs(sample.humidity_pct - 52.40) < 1e-6
    assert abs(sample.pressure_hpa - 1012.5) < 1e-6
    assert math.isnan(sample.lux)

    # With FLAG_LIGHT_OK and positive lux_val -> lux decoded
    pkt_lux = struct.pack(
        "<IHHhhHHHhhhBHH",
        42040, 32768 + 520, 1420, 3625, 2410, 5240, 10125, 215, 10, -20, 981, 74, 811, flags | FLAG_LIGHT_OK
    )
    sample_lux = telemetry_to_sensor_sample(unpack_nexus_packet(pkt_lux))
    assert sample_lux.lux == 215.0


def test_pc_ble_mode_dialog_cli_and_streaming_processor(monkeypatch):
    """Verify --ble CLI flags, ModeDialog BLE card, LiveSession BLE reader wiring, and locked HR passthrough."""
    import sys
    from PySide6.QtWidgets import QApplication
    from desktop.workstation_runtime import LiveSession, ModeConfig, ModeDialog, StreamingFeatureProcessor, choose_mode
    from src.serial_io.ble_reader import BLEReader

    _app = QApplication.instance() or QApplication([])

    # CLI flags in either order
    monkeypatch.setattr(sys, "argv", ["patient_app", "--ble", "--ble-device=AA:BB:CC:DD:EE:FF"])
    cfg1 = choose_mode("Test", default_mode="live")
    assert cfg1 is not None and cfg1.mode == "ble" and cfg1.ble_device == "AA:BB:CC:DD:EE:FF"

    monkeypatch.setattr(sys, "argv", ["patient_app", "--ble-device", "ENDO-TWIN-BLE (11:22:33:44:55:66)", "-b"])
    cfg2 = choose_mode("Test", default_mode="live")
    assert cfg2 is not None and cfg2.mode == "ble" and cfg2.ble_device == "11:22:33:44:55:66"

    # ModeDialog instantiates with BLE controls and produces ble ModeConfig
    dlg = ModeDialog("Test BLE Mode", auto_scan_ble=False)
    try:
        assert hasattr(dlg, "ble_device")
        assert hasattr(dlg, "ble_scan_btn")
        dlg.ble_device.setCurrentText("ENDO-TWIN-BLE (AA:BB:CC:DD:EE:FF) [-58 dBm]")
        dlg._accept("ble")
        assert dlg.choice is not None
        assert dlg.choice.mode == "ble"
        assert dlg.choice.ble_device == "AA:BB:CC:DD:EE:FF"
    finally:
        dlg.close()

    # LiveSession wires BLEReader when mode == "ble"
    started = {}
    monkeypatch.setattr(BLEReader, "start", lambda self: started.setdefault("target", self.target))
    monkeypatch.setattr(BLEReader, "stop", lambda self: started.setdefault("stopped", True))
    sess = LiveSession(ModeConfig(mode="ble", ble_device="ENDO-TWIN-BLE"))
    try:
        sess.start()
        assert isinstance(sess.reader, BLEReader)
        assert started.get("target") == "ENDO-TWIN-BLE"
    finally:
        sess.stop()
    assert started.get("stopped") is True

    # StreamingFeatureProcessor honors BLE firmware 50 Hz locked HR & finger-off honesty
    proc = StreamingFeatureProcessor()
    t0 = 1700001000.0
    row = None
    for i in range(40):
        ti = i / 25.0
        s = SensorSample(
            timestamp_s=t0 + ti,
            ms=int(ti * 1000),
            ir=int(32768 + 600 * math.sin(2 * math.pi * (74.0 / 60.0) * ti)),
            red=0,
            ax_g=0.0, ay_g=0.0, az_g=1.0,
            gx_dps=0.0, gy_dps=0.0, gz_dps=0.0,
            temp_c=35.8,
            gsr_raw=1400,
            lux=float("nan"),
            status=0,
            source="ble_gatt",
        )
        setattr(s, "fw_hr_bpm", 74.0)
        setattr(s, "fw_rr_ms", 811.0)
        setattr(s, "fw_hr_locked", True)
        out = proc.process(s)
        if out is not None:
            row = out
    assert row is not None
    assert row["hr_bpm"] == 74.0
    assert row["ppg_quality"] >= 0.85

    # Finger lifted -> strict honesty (no fake HR)
    s_off = SensorSample(
        timestamp_s=t0 + 2.5,
        ms=2500,
        ir=0,
        red=0,
        ax_g=0.0, ay_g=0.0, az_g=1.0,
        gx_dps=0.0, gy_dps=0.0, gz_dps=0.0,
        temp_c=35.8,
        gsr_raw=1400,
        lux=float("nan"),
        status=0x01,
        source="ble_gatt",
    )
    row_off = proc.process(s_off)
    assert row_off is not None
    assert row_off["hr_bpm"] is None
    assert row_off["ppg_quality"] == 0.0


@pytest.mark.xfail(
    strict=False,
    reason="Legacy Qt PatientWindow is feature-frozen (see legacy/README.md); its top-bar BLE "
           "controls drifted after Stitch became the primary UI. The active path is test_pc_ble_*.",
)
def test_patient_window_exposes_ble_connect_controls(monkeypatch):
    """Verify PC Patient Workstation exposes top-bar and Wearable Device BLE controls."""
    from PySide6.QtWidgets import QApplication
    from desktop.patient_app.main import PatientWindow
    from desktop.workstation_runtime import LiveSession, ModeConfig

    _app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(LiveSession, "start", lambda self: None)
    monkeypatch.setattr(LiveSession, "stop", lambda self: None)

    win = PatientWindow(ModeConfig(mode="ble", ble_device="ENDO-TWIN-BLE"), participant_id="TEST-BLE-PT")
    try:
        assert hasattr(win, "quick_ble_btn")
        assert "BLE" in win.quick_ble_btn.text()
        assert hasattr(win, "wearable_pill")
        assert "BLE" in win.wearable_pill.text()
        assert hasattr(win, "wd_ble_combo")
        assert hasattr(win, "wd_ble_scan_btn")
        assert hasattr(win, "wd_ble_connect_btn")
        assert hasattr(win, "wd_ble_status")
        assert "Bluetooth LE" in win.wd_info_labels["Connection:"].text()
    finally:
        win.close()
