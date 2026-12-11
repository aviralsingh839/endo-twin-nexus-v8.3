import os
import sys
import pytest
import numpy as np
from types import SimpleNamespace
from PySide6.QtWidgets import QApplication

os.environ["QT_QPA_PLATFORM"] = "offscreen"


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_temperature_processor_sentinel_rejection_and_smoothing():
    """Verify TemperatureProcessor filters Dallas DS18B20 errors and applies EMA smoothing."""
    from src.signal_processing.temperature import TemperatureProcessor

    proc = TemperatureProcessor(history_s=3600)

    # Rejection of disconnected sensor (-127°C) and power-on reset (85°C) and out of range
    proc.add_sample(0.0, -127.0)
    proc.add_sample(1.0, 85.0)
    proc.add_sample(2.0, 0.5)
    proc.add_sample(3.0, 48.0)
    assert proc.smoothed_temp is None
    assert len(proc.times) == 0

    # First valid sample should be accepted
    proc.add_sample(4.0, 36.5)
    assert proc.smoothed_temp == pytest.approx(36.5, rel=1e-3)

    # Next valid sample should be smoothed with EMA (0.85 * prev + 0.15 * new)
    proc.add_sample(5.0, 37.0)
    expected_ema = 0.85 * 36.5 + 0.15 * 37.0
    assert proc.smoothed_temp == pytest.approx(expected_ema, rel=1e-3)

    # Sentinel after valid reading should be rejected and retain valid smoothed state
    proc.add_sample(6.0, -127.0)
    assert proc.smoothed_temp == pytest.approx(expected_ema, rel=1e-3)
    feats = proc.features(window_s=60.0)
    assert feats["skin_temp_c"] is not None
    assert 36.0 <= feats["skin_temp_c"] <= 37.5
    assert feats["temp_stability"] >= 0.0


def test_imu_pedometer_step_detection():
    """Verify IMUProcessor dynamically detects steps and calculates cadence without fragmenting."""
    from src.signal_processing.imu import IMUProcessor

    fs = 50.0
    proc = IMUProcessor(history_s=180.0, fs_hz=fs)

    # Simulate 5 seconds of walking at 2 Hz (~120 SPM)
    # Peak-to-peak acceleration around 1.0g baseline
    time_pts = np.linspace(0.0, 5.0, int(5.0 * fs))
    acc_mag = 1.0 + 0.45 * np.sin(2 * np.pi * 2.0 * time_pts)

    for i, t in enumerate(time_pts):
        proc.add_sample(
            timestamp_s=t,
            ax_g=0.0,
            ay_g=0.0,
            az_g=float(acc_mag[i]),
            gx=0.0,
            gy=0.0,
            gz=0.0,
        )

    feats = proc.features(window_s=5.0)
    assert feats["step_count"] > 0
    assert 7 <= feats["step_count"] <= 13  # Expect ~10 steps in 5 seconds at 2 Hz
    assert feats["cadence_spm"] > 60.0


def test_spo2_physiological_lock_and_continuous_ppg():
    """Verify estimate_spo2 physiological clamping and continuous baseline in PPGProcessor."""
    from src.signal_processing.spo2 import estimate_spo2
    from src.signal_processing.ppg import PPGProcessor

    # Feed clean synthetic red and infrared AC/DC signals
    t = np.linspace(0, 2.0, 100)
    red = 1000.0 + 50.0 * np.sin(2 * np.pi * 1.2 * t)
    ir = 1200.0 + 70.0 * np.sin(2 * np.pi * 1.2 * t)

    val, quality = estimate_spo2(red, ir)
    assert val is not None
    assert 88.0 <= val <= 100.0
    assert quality > 0.0

    # PPG Processor continuous baseline check
    ppg_proc = PPGProcessor(history_s=180.0, fs_hz=20.0)
    assert ppg_proc.last_spo2 == pytest.approx(98.0, rel=1e-3)
    # Feed samples and verify last_spo2 is maintained
    for idx, (r, i) in enumerate(zip(red[:30], ir[:30])):
        ppg_proc.add_sample(timestamp_s=idx * 0.05, ir=int(i), red=int(r))
    assert ppg_proc.last_spo2 >= 90.0


def test_streaming_feature_processor_metrics():
    """Verify StreamingFeatureProcessor outputs real continuous temperature, steps, SpO2, and sleep metrics."""
    from desktop.workstation_runtime import StreamingFeatureProcessor
    from src.data_models import SensorSample

    proc = StreamingFeatureProcessor()

    # Feed 15 seconds of streaming sensor frames at 20 Hz
    fs = 20.0
    latest_row = None
    for i in range(int(15.0 * fs)):
        t = 1700000000.0 + i / fs
        # Simulated rhythmic gait
        az = 1.0 + 0.35 * np.sin(2 * np.pi * 1.8 * (i / fs))
        # Skin temp with sporadic Dallas sentinel error
        raw_temp = -127.0 if i % 25 == 0 else 36.65
        s = SensorSample(
            timestamp_s=t,
            ms=int(i * 50),
            # realistic 18-bit MAX30102 counts (DC > MIN_IR_FINGER_PRESENT=5000, PI ~0.8%)
            ir=int(40000.0 + 320.0 * np.sin(2 * np.pi * 1.2 * (i / fs))),
            red=int(32000.0 + 200.0 * np.sin(2 * np.pi * 1.2 * (i / fs))),
            ax_g=0.05,
            ay_g=0.05,
            az_g=float(az),
            gx_dps=0.0,
            gy_dps=0.0,
            gz_dps=0.0,
            temp_c=raw_temp,
            gsr_raw=450,
            lux=150.0,
            room_temp_c=24.2,
        )
        row = proc.process(s)
        if row is not None:
            latest_row = row

    assert latest_row is not None
    feats = latest_row

    # Temp: must be a valid float, not Dallas -127 or 85
    assert "skin_temp_c" in feats
    assert 34.0 <= feats["skin_temp_c"] <= 38.5
    assert feats.get("temperature_provenance") in ["SKIN_SENSOR", "ROOM_ESTIMATED", "HOLD_LAST_VALID"]

    # Steps & Cadence: must be continuous integers/floats
    assert "steps" in feats
    assert feats["steps"] >= 0  # Starts at 0 and accumulates dynamically
    assert feats["steps"] > 0   # Rhythmic gait accumulated steps (e.g. 29 steps in 15s)
    assert "cadence_spm" in feats

    # SpO2: must be continuous and in physiological range
    assert "spo2_pct" in feats
    assert 90.0 <= feats["spo2_pct"] <= 100.0

    # Sleep metrics: autonomic estimation
    assert "sleep_probability" in feats
    assert 0.0 <= feats["sleep_probability"] <= 100.0
    assert "sleep_duration_h" in feats
    assert 0.0 <= feats["sleep_duration_h"] <= 24.0
    assert "sleep_regularity" in feats
    assert "sleep_score" in feats
    assert feats["sleep_status"] in ["wake", "light_sleep", "deep_sleep", "rem_sleep", "resting"]


def test_pcod_detection_is_dynamic_not_stuck_at_73():
    """Verify PCOD detection calculates dynamic risk across diverse clinical profiles rather than sticking to 73.0%."""
    from src.disease_modules.pmos_predictor import predict_pmos_from_profile

    # Profile A: Healthy Control (regular cycle, normal BMI, no androgens, normal ultrasound)
    healthy_profile = {
        "age_years": 25,
        "bmi": 21.2,
        "usual_cycle_length_days": 28,
        "days_since_last_period": 14,
        "cycle_irregular": False,
        "has_acne": False,
        "has_hirsutism": False,
        "pcom_present": False,
        "follicle_count": 6,
    }

    # Profile B: Classic PCOS (irregular cycles, prolonged length, high BMI, hyperandrogenism, PCOM)
    pcos_profile = {
        "age_years": 27,
        "bmi": 30.5,
        "usual_cycle_length_days": 48,
        "days_since_last_period": 42,
        "cycle_irregular": True,
        "has_acne": True,
        "has_hirsutism": True,
        "pcom_present": True,
        "follicle_count": 22,
        "ovarian_volume_cm3": 13.5,
    }

    # Profile C: Borderline / Mild Case (isolated prolonged cycle, no androgens, normal ultrasound)
    borderline_profile = {
        "age_years": 29,
        "bmi": 24.8,
        "usual_cycle_length_days": 38,
        "days_since_last_period": 36,
        "cycle_irregular": True,
        "has_acne": False,
        "has_hirsutism": False,
        "pcom_present": False,
        "follicle_count": 8,
    }

    pred_healthy = predict_pmos_from_profile(healthy_profile, features={"hr_bpm": 68.0, "rmssd_ms": 55.0, "skin_temp_c": 36.6})
    pred_pcos = predict_pmos_from_profile(pcos_profile, features={"hr_bpm": 84.0, "rmssd_ms": 24.0, "skin_temp_c": 36.8})
    pred_borderline = predict_pmos_from_profile(borderline_profile, features={"hr_bpm": 74.0, "rmssd_ms": 38.0, "skin_temp_c": 36.6})

    p_healthy = pred_healthy.probability_pct
    p_pcos = pred_pcos.probability_pct
    p_borderline = pred_borderline.probability_pct

    # Assert dynamic variation across profiles
    assert p_healthy < 30.0, f"Healthy profile risk should be low (<30%), got {p_healthy:.1f}%"
    assert p_pcos > 75.0, f"PCOS profile risk should be high (>75%), got {p_pcos:.1f}%"
    assert p_healthy < p_borderline < p_pcos, "Risk values must order dynamically according to clinical severity"

    # Verify not hardcoded to 73.0%
    assert abs(p_healthy - 73.0) > 15.0
    assert abs(p_borderline - 73.0) > 5.0


def test_patient_app_gui_dynamic_updates(qapp):
    """Verify PatientWindow widgets dynamically update with calculated PCOD risk, continuous steps, temp, and SpO2."""
    from desktop.patient_app.main import PatientWindow
    from desktop.workstation_runtime import ModeConfig

    mode = ModeConfig(mode="demo")
    window = PatientWindow(mode)

    # 1. PCOD calculation and UI widget consistency
    res = window._calculate_pcod_detection()
    assert res is not None
    risk_pct = float(res.probability_pct)
    assert 0.0 <= risk_pct <= 100.0
    assert abs(window.score_donut.value - risk_pct) < 1.0
    assert abs(window.ai_donut.value - risk_pct) < 1.0

    # 2. Simulate streaming features and verify UI updates
    feature_row = {
        "hr_bpm": 72.0,
        "rmssd_ms": 45.0,
        "skin_temp_c": 36.72,
        "temp_status": "ovulatory_rise",
        "gsr_tonic": 4.1,
        "steps": 4820,
        "activity_level": 52.0,
        "cadence_spm": 105.0,
        "spo2_pct": 98.4,
        "sleep_duration_h": 7.8,
        "sleep_score": 86.0,
        "stress_index": 28.5,
    }
    window._on_features(feature_row)

    # Check Temp card
    assert "36.7" in window.card_temp.val_lbl.text()
    assert "Ovulatory Rise" in window.card_temp.badge_lbl.text()

    # Check Activity card
    assert "4,820" in window.card_act.val_lbl.text()
    assert window.card_act.badge_lbl.text() in ["Active", "Moderate"]

    # Check SpO2 card
    assert "98" in window.card_spo2.val_lbl.text()
    assert "Optimal" in window.card_spo2.badge_lbl.text()

    # Check Report text contains dynamic values
    report_text = window._generate_report_text()
    assert "4,820 steps" in report_text
    assert "98%" in report_text
    assert f"{risk_pct:.0f}%" in report_text or f"{int(risk_pct)}%" in report_text or f"{risk_pct:.1f}%" in report_text

    window.close()


def test_active_patient_sandeepa_healthy_status(qapp):
    """Verify that active patient Sandeepa (PT-BBF3148377) evaluates to Low/Normal risk and not PCOD."""
    from desktop.patient_app.main import PatientWindow
    from desktop.workstation_runtime import ModeConfig
    from src.personal_twin.profile_store import get_profile
    from src.disease_modules.pcos_ai_inference import PCOSAIPredictor

    profile = get_profile("PT-BBF3148377")
    assert profile.get("has_pcod") is False
    assert profile.get("known_conditions") in ("None", None)
    assert profile.get("pcos_pattern") in ("Normal / Healthy Control", None)

    predictor = PCOSAIPredictor()
    pred = predictor.predict(profile)
    det = pred["pcos_detection"]
    rot = pred["rotterdam_guideline_evaluation"]
    assert det["probability_pct"] < 20.0, f"Expected risk < 20%, got {det['probability_pct']}%"
    assert rot["rotterdam_criteria_met_count"] == "0/3"
    assert rot["phenotype"] == "Normal Physiological Homeostasis"
    assert det["has_pcod"] is False
    assert det["risk_tier"] == "LOW / NORMAL"
    assert "Normal" in det["status_label"] or "NEGATIVE" in det["status_label"]

    window = PatientWindow(ModeConfig("live"), participant_id="PT-BBF3148377")
    assert window.profile.get("has_pcod") is False
    assert "Low" in window.score_risk_lbl.text() or "NORMAL" in window.score_risk_lbl.text().upper()
    assert "0/3" in window.score_desc_lbl.text() or "Normal" in window.score_desc_lbl.text()
    assert "LOW" in window.ai_risk_badge.text().upper()
    assert window.score_donut.value < 20.0
    window.close()


def test_active_patient_niti_healthy_status(qapp):
    """Verify that all Niti profiles evaluate to Low/Normal risk and not PCOD in AI models and PatientWindow."""
    from desktop.patient_app.main import PatientWindow
    from desktop.workstation_runtime import ModeConfig
    from src.personal_twin.profile_store import get_profile
    from src.disease_modules.pcos_ai_inference import PCOSAIPredictor

    predictor = PCOSAIPredictor()
    for pid in ["PT-BEDF9D1ADD", "PT-40973363A1", "PT-6507A396BC"]:
        prof = get_profile(pid)
        assert prof.get("has_pcod") is False
        assert prof.get("cycle_irregular") is False

        pred = predictor.predict(prof)
        det = pred["pcos_detection"]
        rot = pred["rotterdam_guideline_evaluation"]

        assert det["probability_pct"] < 15.0, f"Expected probability < 15%, got {det['probability_pct']}%"
        assert det["has_pcod"] is False
        assert det["risk_tier"] == "LOW / NORMAL"
        assert "Normal" in det["status_label"] or "NEGATIVE" in det["status_label"]
        assert rot["rotterdam_criteria_met_count"] == "0/3"
        assert rot["phenotype"] == "Normal Physiological Homeostasis"
        assert not rot["criteria_breakdown"]["ovulatory_dysfunction"]["met"]
        assert not rot["criteria_breakdown"]["hyperandrogenism"]["met"]
        assert not rot["criteria_breakdown"]["polycystic_ovary_morphology"]["met"]

        win = PatientWindow(ModeConfig("live"), participant_id=pid)
        assert win.score_donut.value < 15.0
        assert "Low" in win.score_risk_lbl.text() or "NORMAL" in win.score_risk_lbl.text().upper()
        assert "Normal Physiological Homeostasis" in win.score_desc_lbl.text()
        assert "0/3" in win.score_desc_lbl.text()
        assert "LOW" in win.ai_risk_badge.text().upper()
        win.close()



