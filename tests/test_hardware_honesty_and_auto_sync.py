import sys
import os
import pytest
from datetime import datetime
from PySide6.QtWidgets import QApplication, QLabel
from desktop.workstation_runtime import ModeConfig
from desktop.patient_app.main import PatientWindow
from desktop.doctor_app.main_enhanced import DoctorWindow
from src.personal_twin.profile_store import (
    get_latest_self_learned_participant, list_profiles, get_profile, record_self_learning_selection
)
from src.disease_modules.pcos_ai_inference import PCOSAIPredictor


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_latest_self_learned_patient_defaults(qapp):
    """Test that latest self-learned participant opens by default and list_profiles is sorted by timestamp descending."""
    record_self_learning_selection("PT-BBF3148377")
    latest_pid = get_latest_self_learned_participant()
    assert latest_pid is not None
    assert latest_pid == "PT-BBF3148377"  # Sandeepa

    profiles = list_profiles()
    # Ensure not sorted alphabetically
    names = [p.get("patient_name", "") for p in profiles]
    assert names != sorted(names), "Profiles should not be sorted alphabetically"
    # Ensure first profile in list is the latest self-learned profile
    assert profiles[0]["participant_id"] == latest_pid

    # Check Patient Window default
    mode_live = ModeConfig(mode="live")
    pw = PatientWindow(mode_live)
    assert pw.participant_id == latest_pid
    assert pw.patient_name == "Sandeepa"
    pw.close()

    # Check Doctor Window default
    dw = DoctorWindow(mode_live)
    assert dw.current_case is not None
    assert dw.current_case.patient == "Sandeepa"
    assert dw.current_case.alias == latest_pid
    dw.close()


def test_hardware_disconnected_honesty_patient_app(qapp):
    """Test that Patient Workstation shows '--' and honest disconnected messages without fake data."""
    mode_live = ModeConfig(mode="live")
    pw = PatientWindow(mode_live)

    # Vitals should be '--' and 'Standby' when hardware is disconnected
    assert pw.card_hr.val_lbl.text() == "--"
    assert pw.card_hr.badge_lbl.text() == "Standby"
    assert pw.card_hrv.val_lbl.text() == "--"
    assert pw.card_temp.val_lbl.text() == "--"
    assert pw.card_gsr.val_lbl.text() == "--"
    assert pw.card_spo2.val_lbl.text() == "--"

    # Ribbon values should be '--'
    assert pw.ribbon_vals["hr"].text() == "♥ --"
    assert pw.ribbon_vals["temp"].text() == "🌡 --"
    assert pw.ribbon_vals["gsr"].text() == "⚡ --"

    # Wearable pill and badges must indicate disconnected with stabilization guidance
    pill_text = pw.wearable_pill.text()
    assert "Wearable Disconnected" in pill_text
    assert "Click to Connect" in pill_text

    badge_text = pw.live_conn_badge.text()
    assert "Disconnected" in badge_text

    # Live graphs should have empty streams initially in live mode
    assert len(pw.live_graph.streams["Heart Rate"]) == 0
    assert len(pw.mon_graph.streams["Heart Rate"]) == 0
    pw.close()


def test_hardware_disconnected_honesty_doctor_app(qapp):
    """Test that Doctor Workstation does not fabricate waveform data when hardware is disconnected."""
    mode_live = ModeConfig(mode="live")
    dw = DoctorWindow(mode_live)

    # In live mode without hardware packets, series should be empty
    series = dw._doctor_series("ecg")
    assert series == [], "Doctor app should not fabricate waveforms when disconnected"

    status_text = dw.top_stream_btn.text()
    assert "Hardware Disconnected" in status_text
    badge_text = dw.dash_live_badge.text()
    assert "AWAITING HARDWARE" in badge_text
    assert "15-30s" in badge_text
    dw.close()


def test_auto_sync_current_date(qapp):
    """Test that date is dynamically synced with datetime.now() and no static 2026 dates remain."""
    mode_live = ModeConfig(mode="live")
    pw = PatientWindow(mode_live)

    now = datetime.now()
    cur_year = str(now.year)
    cur_month = now.strftime("%b")

    # Top clock label
    assert cur_year in pw.clock_label.text()
    assert cur_month in pw.clock_label.text()

    # Symptom table should have today's date in row 0
    today_str = now.strftime("%d %b %Y")
    table_date = pw.symptoms_table.item(0, 0).text()
    assert table_date == today_str
    pw.close()


def test_dynamic_hormonal_health_score(qapp):
    """Test that Hormonal Health Score uses trained Voting Ensemble AI model dynamically."""
    mode_live = ModeConfig(mode="live")
    pw = PatientWindow(mode_live)

    res = pw._calculate_pcod_detection()
    assert res is not None
    assert hasattr(res, "probability_pct")
    assert hasattr(res, "risk_tier")
    assert hasattr(res, "phenotype")
    assert hasattr(res, "domain_scores")
    assert hasattr(res, "criteria")

    # Verify score is not static 34.4% (the old rule value)
    assert res.probability_pct != 34.4
    assert 0.0 <= res.probability_pct <= 100.0
    pw.close()


def test_cycle_tracker_date_and_lmp_dynamic_calculation(qapp):
    """Test that cycle tracker dates match actual calendar dates and cycle days are calculated from LMP."""
    from datetime import date, timedelta
    from desktop.ui_components import CycleTrackerWidget

    today = date.today()
    # Assume LMP was 17 days ago, so today is Cycle Day 18
    lmp = today - timedelta(days=17)
    widget = CycleTrackerWidget(current_day=18, cycle_length=28, last_period_date=lmp)

    assert widget.last_period_date == lmp
    assert widget.current_day == 18
    assert "Day 18 of 28" in widget.day_lbl.text()

    # Verify the 7 columns in the interactive calendar strip
    days_from_sunday = (today.weekday() + 1) % 7
    start_of_week = today - timedelta(days=days_from_sunday)
    expected_week_dates = [start_of_week + timedelta(days=i) for i in range(7)]

    assert widget.cal_layout.count() == 7
    for idx, d_date in enumerate(expected_week_dates):
        col_item = widget.cal_layout.itemAt(idx)
        col_layout = col_item.layout()
        assert col_layout is not None

        # 1. Day name label (S, M, T, W, T, F, S)
        d_name_lbl = col_layout.itemAt(0).widget()
        # 2. Date button (date on that day: d_date.day)
        d_btn = col_layout.itemAt(1).widget()
        # 3. Cycle day label (d{cycle_day_on_that_day})
        c_lbl = col_layout.itemAt(2).widget()

        assert d_btn.text() == str(d_date.day), f"Button should display the calendar date on that day: {d_date.day}"
        expected_c_day = (d_date - lmp).days + 1
        assert c_lbl.text() == f"d{expected_c_day}", f"Sub-label should display calculated cycle day: d{expected_c_day}"
        assert f"Date: {d_date.day}" in d_btn.toolTip()
        assert f"Cycle Day: {expected_c_day}" in d_btn.toolTip()

        if d_date == today:
            assert "TODAY" in d_btn.toolTip()

    # Test step_day
    widget.step_day(1)
    assert widget.current_day == 19
    assert widget.last_period_date == today - timedelta(days=18)


def test_patient_app_zero_fabricated_data_disconnected(qapp):
    """Test that Today's Timeline, Your Progress, AI Insights, Ultrasound, and Recent Analysis show ZERO fake data when disconnected."""
    mode_live = ModeConfig(mode="live")
    pw = PatientWindow(mode_live)

    # 1. Today's Timeline must NOT contain fabricated connection or steps
    timeline_texts = []
    for i in range(pw.timeline_events_layout.count()):
        item = pw.timeline_events_layout.itemAt(i)
        if item.layout():
            l = item.layout()
            for j in range(l.count()):
                w = l.itemAt(j).widget()
                if w and hasattr(w, "text"):
                    timeline_texts.append(w.text())

    joined_timeline = " ".join(timeline_texts)
    assert "Wearable connected ESP32-S3" not in joined_timeline
    assert "3,452 steps" not in joined_timeline
    assert "Hardware Disconnected" in joined_timeline
    assert "15–30s on skin" in joined_timeline or "15-30s on skin" in joined_timeline
    assert "Menstrual Cycle" in joined_timeline

    # 2. Your Progress rings must show '--' when disconnected
    assert pw.ring_consistency.title == "--"
    assert pw.ring_consistency.percent == 0.0
    assert pw.ring_activity.title == "--"
    assert pw.ring_activity.percent == 0.0
    assert pw.ring_sleep.title == "--"
    assert pw.ring_sleep.percent == 0.0
    assert pw.ring_symptoms.title == "--"
    assert pw.ring_symptoms.percent == 0.0

    # 3. AI Insights must NOT show fake HRV or fake skin temp statements
    insight_texts = []
    for i in range(pw.ai_insights_layout.count()):
        item = pw.ai_insights_layout.itemAt(i)
        w = item.widget()
        if w:
            for child in w.findChildren(QLabel):
                insight_texts.append(child.text())

    joined_insights = " ".join(insight_texts)
    assert "Your HRV is 12% higher" not in joined_insights
    assert "Your skin temperature shows a slight rise" not in joined_insights
    assert "Wearable Disconnected" in joined_insights
    assert "15–30s for vitals stabilization" in joined_insights or "15-30s for vitals" in joined_insights

    # 4. Ultrasound Analysis must show '--' and 'Awaiting Scan' when no scan uploaded
    assert pw.us_stat_labels["Follicle Count:"].text() == "--"
    assert pw.us_stat_labels["Largest Follicle:"].text() == "--"
    assert pw.us_stat_labels["Ovarian Volume:"].text() == "--"
    assert pw.us_stat_labels["PCOS Pattern:"].text() == "Awaiting Scan"
    assert pw.us_viewer.analyzed is False

    # 5. Recent Analysis sparkline must be empty when disconnected in live mode
    assert len(pw.risk_trend_spark.values) == 0
    assert "Awaiting wearable diagnostic data" in pw.risk_trend_note.text()
    assert "10 min continuous wear" in pw.risk_trend_note.text()

    # 6. Sleep & Stress architecture page must show honest '--' when disconnected
    assert pw.sleep_duration_lbl.text() == "--"
    assert "-- / 100" in pw.sleep_score_lbl.text()
    assert pw.sleep_stage_labels["Deep Sleep"].text() == "-- (--%)"
    assert pw.sleep_stage_labels["REM Sleep"].text() == "-- (--%)"
    assert pw.sleep_stage_labels["Light Sleep"].text() == "-- (--%)"
    assert pw.stress_tonic_lbl.text() == "-- µS"
    assert "Awaiting Telemetry" in pw.stress_status_lbl.text()
    assert "--" in pw.stress_lfhf_lbl.text()
    assert "-- µS" in pw.stress_eda_lbl.text()

    pw.close()

