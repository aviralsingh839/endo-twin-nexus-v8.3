"""Comprehensive V12.0 Pure-Software Model Honesty, Accuracy & Research Verification Suite.

Empirically verifies all 6 upgrade phases:
1. Cycle(R/I) directionality (4=Irregular raises PCOS probability vs 2=Regular).
2. bleeding_duration_days vs cycle_interval_days separation (no OOD scaler spike).
3. Fold-isolated ClinicalPCOSPreprocessor outlier clipping (LH=2018, FSH=5052,
   Vit D3=6014.66, AMH='a') with zero test-fold leakage + endocrine engineered features.
4. Patient-level deduplication across Kerala dataset mirrors & noisy column removal.
5. Tier A / B / C auto-routing, Bayes 10% population prevalence calibration, and
   Split-Conformal LAC UNCERTAIN_ABSTAIN_NEEDS_TEST on borderline / sparse cases.
6. Conformal-VoI stepwise triage runs cleanly on PCOS_data.csv with empirical coverage & savings.
7. Honest longitudinal remission tracker (`pcos_healing.py`): baseline-only abstention on single
   visits, zero fabricated defaults/projections, and accurate IMPROVING / WORSENING / MIXED detection.
8. Honest multi-system complications (ACOG >=90d endometrial alert, ADA 2024 HOMA-IR only with
   both glucose+insulin, validated STOP-BANG OSA, CLINICAL_DATA_NEEDED on missing inputs).
9. PCOSEngine zero `is_healthy` lab fabrication & clean ML execution without silent crashes.
10. Continuous HPO-Axis ODE simulator (zero discrete `is_healthy` equation switch).
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]

from src.disease_branches.pcos_engine import PCOSEngine
from src.disease_modules.hormonal_neural_ode import MechanisticHPOAxisODESimulator
from src.disease_modules.pcos_ai_inference import (
    PCOSAIPredictor,
    extract_bleeding_duration_days,
    extract_cycle_interval_days,
)
from src.disease_modules.pcos_complications import PCOSComplicationContextEngine
from src.disease_modules.pcos_healing import (
    PCODComplicationsAndHealingEngine,
    compute_stop_bang_score,
)
from src.evaluation.clinical_preprocessor import (
    ClinicalPCOSPreprocessor,
    TIER_A_FEATURES,
    TIER_B_LABS,
    TIER_C_ULTRASOUND,
    bayes_prior_odds_adjust,
    deduplicate_pcos_patients,
    drop_noisy_pcos_columns,
)
from src.research_dynamics.conformal_voi_triage import run_conformal_voi_triage_benchmark


# ==============================================================================
# 1. CYCLE(R/I) DIRECTIONALITY & BLEEDING VS INTERVAL SEPARATION
# ==============================================================================

def test_cycle_ri_directionality_irregular_increases_risk():
    """Verify cycle_irregular=True maps to 4.0 and strictly raises predicted PCOS risk vs False."""
    predictor = PCOSAIPredictor()

    base_patient = {
        "age": 26,
        "bmi": 24.5,
        "whr": 0.85,
        "pulse": 74,
        "sbp": 116,
        "dbp": 76,
        "bleeding_duration_days": 5,
        "hirsutism": False,
        "acne": True,
        "hair_loss": False,
        "skin_darkening": False,
        "weight_gain": True,
        "exercise": False,
        "fast_food": True,
    }

    reg = dict(base_patient, cycle_irregular=False)
    irreg = dict(base_patient, cycle_irregular=True)

    df_reg = predictor.normalize_input(reg, target_features=TIER_A_FEATURES)
    df_irreg = predictor.normalize_input(irreg, target_features=TIER_A_FEATURES)
    assert float(df_reg["Cycle(R/I)"].iloc[0]) == 2.0
    assert float(df_irreg["Cycle(R/I)"].iloc[0]) == 4.0

    res_reg = predictor.predict(reg)
    res_irreg = predictor.predict(irreg)

    p_reg = res_reg["pcos_detection"]["calibrated_probability_clinic"]
    p_irreg = res_irreg["pcos_detection"]["calibrated_probability_clinic"]
    assert p_irreg > p_reg, f"Expected irregular cycle ({p_irreg:.4f}) > regular cycle ({p_reg:.4f})"


def test_bleeding_duration_vs_cycle_interval_separation():
    """Verify passing cycle_length=48 NEVER injects 48 into CSV bleeding duration column."""
    predictor = PCOSAIPredictor()

    # Case A: User passes inter-menstrual cycle_length=48 (NO bleeding duration)
    patient_48 = {
        "age": 25,
        "bmi": 25.0,
        "cycle_length": 48,
        "hirsutism": True,
    }
    norm = predictor.normalize_input(patient_48, target_features=TIER_A_FEATURES)
    assert pd.isna(norm["Cycle length(days)"].iloc[0]), "Inter-menstrual cycle_length=48 must NOT enter bleeding duration column!"
    # And Cycle(R/I) should be inferred as Irregular (4.0) because interval 48 > 35
    assert float(norm["Cycle(R/I)"].iloc[0]) == 4.0
    assert extract_cycle_interval_days(patient_48) == 48.0
    assert extract_bleeding_duration_days(patient_48) is None

    # Case B: User explicitly passes both bleeding_duration_days=5 and cycle_interval_days=48
    patient_both = {
        "age": 25,
        "bmi": 25.0,
        "cycle_interval_days": 48,
        "bleeding_duration_days": 5,
    }
    norm_both = predictor.normalize_input(patient_both, target_features=TIER_A_FEATURES)
    assert float(norm_both["Cycle length(days)"].iloc[0]) == 5.0
    assert extract_cycle_interval_days(patient_both) == 48.0
    assert extract_bleeding_duration_days(patient_both) == 5.0

    # Rotterdam Criterion 1 still recognizes cycle_interval_days=48 as oligomenorrhea
    res = predictor.predict(patient_both)
    assert res["rotterdam_guideline_evaluation"]["criteria_breakdown"]["ovulatory_dysfunction"]["met"] is True


# ==============================================================================
# 2. FOLD-ISOLATED OUTLIER CLIPPING & ZERO TEST-FOLD LEAKAGE
# ==============================================================================

def test_fold_isolated_preprocessor_handles_corrupted_csv_with_zero_leakage():
    """Verify ClinicalPCOSPreprocessor handles LH=2018, FSH=5052, Vit D3=6014.66, AMH='a' with zero leakage."""
    df = pd.read_csv(ROOT / "data" / "public" / "PCOS_data.csv")
    df.columns = [str(c).strip() for c in df.columns]
    cols = TIER_A_FEATURES + TIER_B_LABS

    # Split into clean train fold and adversarial test fold with extreme typos + text corruption
    X_train = df[cols].iloc[:400].copy()
    X_test_clean = df[cols].iloc[400:].copy()
    X_test_corrupted = X_test_clean.copy()
    X_test_corrupted["AMH(ng/mL)"] = X_test_corrupted["AMH(ng/mL)"].astype(object)
    X_test_corrupted.iloc[0, X_test_corrupted.columns.get_loc("AMH(ng/mL)")] = "a"
    X_test_corrupted.iloc[1, X_test_corrupted.columns.get_loc("LH(mIU/mL)")] = 2018.0
    X_test_corrupted.iloc[2, X_test_corrupted.columns.get_loc("FSH(mIU/mL)")] = 5052.0
    X_test_corrupted.iloc[3, X_test_corrupted.columns.get_loc("Vit D3 (ng/mL)")] = 6014.66

    prep = ClinicalPCOSPreprocessor(feature_names=cols, as_dataframe=True)
    prep.fit(X_train)
    bounds_before = dict(prep.clip_bounds_)

    out_test = prep.transform(X_test_corrupted)

    # Zero leakage check: clip bounds fitted on X_train must remain untouched after transforming X_test
    assert prep.clip_bounds_ == bounds_before

    # Corrupted string "a" -> NaN in AMH and log1p_amh
    assert pd.isna(out_test["AMH(ng/mL)"].iloc[0])
    assert pd.isna(out_test["log1p_amh"].iloc[0])

    # Physiologically impossible CSV typos are cleanly winsorized using training-fold quantiles
    assert out_test["LH(mIU/mL)"].max() <= 100.0
    assert out_test["FSH(mIU/mL)"].max() <= 150.0
    assert out_test["Vit D3 (ng/mL)"].max() <= 150.0

    # Verify all 6 required engineered endocrine/anthropometric features exist and are valid
    for eng_col in (
        "cycle_irregular_bin",
        "androgen_symptom_burden",
        "bmi_x_whr",
        "pulse_pressure",
        "log1p_amh",
        "log1p_lh_fsh_ratio",
    ):
        assert eng_col in out_test.columns, f"Missing engineered feature: {eng_col}"
    assert set(out_test["cycle_irregular_bin"].dropna().unique()).issubset({0.0, 1.0})


def test_duplicate_cohort_deduplication_and_noisy_column_drop():
    """Verify concatenating mirror copies of PCOS_data.csv collapses duplicates and drops noisy columns."""
    df = pd.read_csv(ROOT / "data" / "public" / "PCOS_data.csv")
    df.columns = [str(c).strip() for c in df.columns]

    # Simulate concatenating 3 identical GitHub mirrors (ranilakshmi + smritig19 + KiruthikaJanakiraman)
    stacked = pd.concat([df, df.copy(), df.copy()], ignore_index=True)
    stacked["hrv_rmssd_ms"] = np.nan  # phantom wearable column

    cleaned = drop_noisy_pcos_columns(stacked)
    for bad_col in ("Blood Group", "Marraige Status (Yrs)", "I beta-HCG(mIU/mL)", "II beta-HCG(mIU/mL)", "hrv_rmssd_ms"):
        assert bad_col not in cleaned.columns, f"Noisy/phantom column was not dropped: {bad_col}"

    deduped, n_removed = deduplicate_pcos_patients(cleaned)
    assert len(deduped) <= len(df)
    assert n_removed >= 2 * len(df)


# ==============================================================================
# 3. TIER A/B/C AUTO-ROUTING, PREVALENCE SHIFT & CONFORMAL ABSTAIN
# ==============================================================================

def test_tier_routing_and_conformal_abstain():
    """Verify Tier A/B/C auto-routing never invents missing labs and abstains on borderline/sparse inputs."""
    predictor = PCOSAIPredictor()

    # 1. Non-invasive only -> MUST route to tier_a
    tier_a_subject = {
        "age": 24,
        "bmi": 21.0,
        "whr": 0.80,
        "pulse": 70,
        "sbp": 110,
        "dbp": 72,
        "cycle_irregular": False,
        "bleeding_duration_days": 5,
        "hirsutism": False,
        "acne": False,
        "hair_loss": False,
        "skin_darkening": False,
        "weight_gain": False,
        "exercise": True,
        "fast_food": False,
    }
    res_a = predictor.predict(tier_a_subject)
    assert res_a["pcos_detection"]["selected_tier"] == "tier_a"
    assert res_a["tier_routing"]["labs_available"] is False
    assert res_a["tier_routing"]["ultrasound_available"] is False
    assert res_a["pcos_detection"]["conformal_verdict"] == "CONFIDENT_LOW_RISK"
    assert res_a["pcos_detection"]["prediction_set"] == [0]

    # 2. Tier A + Blood hormone panel (no ultrasound) -> MUST route to tier_b
    tier_b_subject = dict(tier_a_subject, amh=7.2, lh=14.0, fsh=4.8, rbs=112.0, cycle_irregular=True, hirsutism=True)
    res_b = predictor.predict(tier_b_subject)
    assert res_b["pcos_detection"]["selected_tier"] == "tier_b"
    assert res_b["tier_routing"]["labs_available"] is True
    assert res_b["tier_routing"]["ultrasound_available"] is False

    # 3. Tier B + Ultrasound follicles -> MUST route to tier_c
    tier_c_subject = dict(tier_b_subject, follicles_l=16, follicles_r=15, endometrium=9.5)
    res_c = predictor.predict(tier_c_subject)
    assert res_c["pcos_detection"]["selected_tier"] == "tier_c"
    assert res_c["pcos_detection"]["conformal_verdict"] == "CONFIDENT_HIGH_RISK"
    assert res_c["pcos_detection"]["prediction_set"] == [1]

    # 4. Bayes prior-odds adjustment (32.7% clinic -> 10% population prevalence)
    p_clin = res_c["pcos_detection"]["calibrated_probability_clinic"]
    p_pop = res_c["pcos_detection"]["calibrated_probability_population"]
    assert 0.0 < p_pop < p_clin < 1.0
    assert pytest.approx(p_pop, abs=1e-3) == bayes_prior_odds_adjust(p_clin, predictor.cohort_prevalence, 0.10)

    # 5. Sparse / empty subject MUST abstain with UNCERTAIN_ABSTAIN_NEEDS_TEST
    res_sparse = predictor.predict({"age": 26})
    assert res_sparse["pcos_detection"]["abstain_triggered"] is True
    assert res_sparse["pcos_detection"]["conformal_verdict"] == "UNCERTAIN_ABSTAIN_NEEDS_TEST"
    assert res_sparse["pcos_detection"]["prediction_set"] == [0, 1]

    # 6. Verify borderline real patients from PCOS_data.csv trigger UNCERTAIN_ABSTAIN_NEEDS_TEST
    df = pd.read_csv(ROOT / "data" / "public" / "PCOS_data.csv")
    df.columns = [str(c).strip() for c in df.columns]
    abstain_count = 0
    for idx in range(0, 100):
        row_dict = {c: df.iloc[idx][c] for c in TIER_A_FEATURES}
        r = predictor.predict(row_dict)
        if r["pcos_detection"]["conformal_verdict"] == "UNCERTAIN_ABSTAIN_NEEDS_TEST":
            abstain_count += 1
    assert abstain_count >= 5, f"Expected borderline Tier A cases to trigger conformal abstention, got {abstain_count}/100"


# ==============================================================================
# 4. CONFORMAL-VoI STEPWISE TRIAGE BENCHMARK
# ==============================================================================

def test_conformal_voi_triage_runs_and_saves_cost_safely():
    """Verify Conformal-VoI stepwise triage runs leak-free on PCOS_data.csv with coverage & cost savings."""
    bench = run_conformal_voi_triage_benchmark(
        data_path=ROOT / "data" / "public" / "PCOS_data.csv",
        output_json_path=None,  # Do not overwrite production benchmark JSON during unit test
        n_splits=3,
        n_repeats=1,
        confidence_level=0.90,
        random_state=42,
    )
    sc = bench["strategy_comparison"]
    cvoi = sc["conformal_voi_stepwise_triage"]
    full = sc["always_full_workup"]

    assert cvoi["mean_cost_inr"] < full["mean_cost_inr"]
    assert cvoi["cost_saved_pct"] > 50.0, f"Expected >50% diagnostic cost savings, got {cvoi['cost_saved_pct']}%"
    assert cvoi["empirical_conformal_coverage"] >= 0.85, f"Coverage too low: {cvoi['empirical_conformal_coverage']}"
    assert cvoi["roc_auc"] >= 0.88
    assert len(bench["candidate_followup_ranking"]) == 4

    # Exact-replay Pareto audit must be present, choose a gate-passing policy or say NOT VALIDATED
    audit = bench["exact_replay_pareto_audit"]
    assert audit["verdict"] in {"PASS", "NOT VALIDATED"}
    if audit["verdict"] == "PASS":
        chosen = next(p for p in audit["policies"] if p["policy"] == audit["selected_policy"])
        assert chosen["passes_gate"] is True
        assert chosen["coverage_lcb"] >= 0.88
    for pol in audit["policies"]:
        assert pol["coverage_lcb"] <= pol["coverage"], pol["policy"]
        assert pol["abstain_ucb"] >= pol["abstain"] - 1e-9, pol["policy"]


def test_pareto_audit_picks_cheapest_gate_passer_and_rejects_all_abstain():
    """Self-check of the policy selection rule on synthetic records (no model fitting)."""
    from src.research_dynamics.conformal_voi_triage import build_exact_replay_pareto_audit

    rng = np.random.RandomState(0)
    n = 60
    ids = np.repeat(np.arange(n), 5)
    y = np.tile(rng.randint(0, 2, n), 5)
    records = {
        "cheap_singletons": {"ids": ids, "y_true": y, "pred_sets": [{int(v)} for v in y], "costs": [0.0] * len(ids)},
        "always_abstain": {"ids": ids, "y_true": y, "pred_sets": [[0, 1] for _ in y], "costs": [4300.0] * len(ids)},
    }
    summary = {
        "cheap_singletons": {"mean_cost_inr": 0.0, "cost_saved_pct": 100.0, "empirical_conformal_coverage": 1.0,
                             "final_abstain_rate": 0.0, "sensitivity_at_90_specificity": 0.9, "ece": 0.02},
        "always_abstain": {"mean_cost_inr": 4300.0, "cost_saved_pct": 0.0, "empirical_conformal_coverage": 1.0,
                           "final_abstain_rate": 1.0, "sensitivity_at_90_specificity": 0.9, "ece": 0.02},
    }
    audit = build_exact_replay_pareto_audit(records, summary)
    assert audit["selected_policy"] == "cheap_singletons"
    assert audit["pareto_frontier"] == ["cheap_singletons"]
    assert next(p for p in audit["policies"] if p["policy"] == "always_abstain")["passes_gate"] is False


# ==============================================================================
# 5. HONEST LONGITUDINAL TRACKING & COMPLICATIONS (ZERO FAKE DEFAULTS)
# ==============================================================================

def test_pcos_healing_baseline_only_and_zero_fabricated_defaults():
    """Verify single visit returns INSUFFICIENT_HISTORY_BASELINE_ONLY and missing labs return CLINICAL_DATA_NEEDED."""
    engine = PCODComplicationsAndHealingEngine()

    # Empty / single-visit profile
    res_empty = engine.evaluate_complications_and_healing(profile={}, telemetry={}, feature_history=[])
    assert res_empty.trend_status == "INSUFFICIENT_HISTORY_BASELINE_ONLY"
    assert res_empty.trajectory_slope_pct_per_month is None
    assert res_empty.projected_30d_score is None
    assert res_empty.projected_60d_score is None
    assert res_empty.projected_90d_score is None
    assert all(d.risk_level == "CLINICAL_DATA_NEEDED" and d.risk_score_pct is None for d in res_empty.complication_domains)

    # Short span (<14 days) also returns INSUFFICIENT_HISTORY_BASELINE_ONLY
    short_hist = [
        {"date": "2026-01-01", "bmi": 28.0, "cycle_interval_days": 50},
        {"date": "2026-01-08", "bmi": 27.6, "cycle_interval_days": 46},
    ]
    res_short = engine.evaluate_complications_and_healing(profile={"bmi": 27.6}, feature_history=short_hist)
    assert res_short.trend_status == "INSUFFICIENT_HISTORY_BASELINE_ONLY"
    assert res_short.projected_90d_score is None


def test_pcos_healing_detects_improving_worsening_and_mixed_trajectories():
    """Verify real OLS/Mann-Kendall tracking detects IMPROVING, WORSENING, and MIXED longitudinal histories."""
    engine = PCODComplicationsAndHealingEngine()

    improving_history = [
        {"date": "2026-01-01", "cycle_interval_days": 58, "bmi": 30.2, "fasting_glucose": 118, "fasting_insulin": 22, "acne": 1, "hirsutism": 1, "fatigue_score": 4},
        {"date": "2026-02-15", "cycle_interval_days": 46, "bmi": 28.8, "fasting_glucose": 106, "fasting_insulin": 16, "acne": 1, "hirsutism": 1, "fatigue_score": 3},
        {"date": "2026-04-01", "cycle_interval_days": 36, "bmi": 27.4, "fasting_glucose": 96, "fasting_insulin": 11, "acne": 0, "hirsutism": 1, "fatigue_score": 1},
        {"date": "2026-05-15", "cycle_interval_days": 31, "bmi": 26.2, "fasting_glucose": 91, "fasting_insulin": 9, "acne": 0, "hirsutism": 0, "fatigue_score": 1},
    ]
    res_imp = engine.evaluate_complications_and_healing(profile=improving_history[-1], feature_history=improving_history)
    assert res_imp.trend_status == "IMPROVING_REMISSION_TREND"
    assert res_imp.trajectory_slope_pct_per_month is not None and res_imp.trajectory_slope_pct_per_month > 0
    assert res_imp.projected_90d_score is None  # Never fabricates 90d cure projections
    assert "menstrual_cycle_interval" in res_imp.domain_trends
    assert res_imp.domain_trends["menstrual_cycle_interval"]["direction"] == "IMPROVING"
    assert res_imp.domain_trends["hormone_labs"]["direction"] == "IMPROVING"

    worsening_history = [
        {"date": "2026-01-01", "cycle_interval_days": 32, "bmi": 24.5, "fasting_glucose": 92, "fasting_insulin": 9, "acne": 0, "hirsutism": 0},
        {"date": "2026-02-15", "cycle_interval_days": 42, "bmi": 26.0, "fasting_glucose": 104, "fasting_insulin": 15, "acne": 1, "hirsutism": 0},
        {"date": "2026-04-01", "cycle_interval_days": 54, "bmi": 27.8, "fasting_glucose": 116, "fasting_insulin": 21, "acne": 1, "hirsutism": 1},
        {"date": "2026-05-15", "cycle_interval_days": 65, "bmi": 29.1, "fasting_glucose": 124, "fasting_insulin": 25, "acne": 1, "hirsutism": 1},
    ]
    res_wors = engine.evaluate_complications_and_healing(profile=worsening_history[-1], feature_history=worsening_history)
    assert res_wors.trend_status == "WORSENING_FLARE_TREND"
    assert res_wors.trajectory_slope_pct_per_month is not None and res_wors.trajectory_slope_pct_per_month < 0
    assert res_wors.domain_trends["menstrual_cycle_interval"]["direction"] == "WORSENING"
    assert res_wors.domain_trends["metabolic"]["direction"] == "WORSENING"

    mixed_history = [
        {"date": "2026-01-01", "cycle_interval_days": 55, "bmi": 24.0},
        {"date": "2026-02-15", "cycle_interval_days": 42, "bmi": 26.0},
        {"date": "2026-04-01", "cycle_interval_days": 32, "bmi": 28.0},
    ]
    res_mix = engine.evaluate_complications_and_healing(profile=mixed_history[-1], feature_history=mixed_history)
    assert res_mix.trend_status == "MIXED_DOMAIN_SIGNALS"


def test_complications_acog_endometrial_stop_bang_and_homa_ir():
    """Verify ACOG >=90d endometrial alert, validated STOP-BANG OSA scoring, and true HOMA-IR gating."""
    engine = PCODComplicationsAndHealingEngine()
    ctx_engine = PCOSComplicationContextEngine()

    # Endometrial >= 90d + STOP-BANG high risk + true HOMA-IR
    prof = {
        "days_since_last_period": 96,
        "fasting_glucose": 118.0,
        "fasting_insulin": 20.0,  # HOMA-IR = 5.83
        "systolic_bp": 144.0,
        "diastolic_bp": 92.0,
        "bmi": 36.2,
        "age": 34,
        "snoring": True,
        "daytime_tiredness": True,
        "observed_apnea": True,
        "neck_circumference_cm": 41.5,
    }
    sb_score, _ = compute_stop_bang_score(prof)
    assert sb_score == 6  # S+T+O+P+B+N = 6 -> HIGH OSA risk

    res = engine.evaluate_complications_and_healing(profile=prof)
    endo = next(d for d in res.complication_domains if "Endometrial" in d.name)
    assert endo.risk_level == "HIGH"
    assert endo.urgency_tier == "Immediate Medical Evaluation"

    gly = next(d for d in res.complication_domains if "Glycemic" in d.name)
    assert pytest.approx(gly.biomarkers["homa_ir"], abs=0.05) == round((118.0 * 20.0) / 405.0, 2)

    osa = next(d for d in res.complication_domains if "Sleep Apnea" in d.name)
    assert osa.risk_level == "HIGH"
    assert osa.biomarkers["stop_bang_score"] == 6

    # Context engine agrees and triggers SAFETY_ALERT_PROMPT_GYN_EVAL
    ctx_items = ctx_engine.evaluate(prof, feature=None)
    endo_ctx = next(it for it in ctx_items if "Endometrial" in it["domain"])
    assert endo_ctx["status"] == "SAFETY_ALERT_PROMPT_GYN_EVAL"

    # Without fasting insulin, HOMA-IR must NOT be fabricated using a hardcoded glucose/insulin
    res_no_ins = engine.evaluate_complications_and_healing(profile={"fasting_glucose": 102.0})
    gly_no_ins = next(d for d in res_no_ins.complication_domains if "Glycemic" in d.name)
    assert "homa_ir" not in gly_no_ins.biomarkers


# ==============================================================================
# 6. PCOS ENGINE HONESTY & CONTINUOUS HPO-AXIS ODE
# ==============================================================================

def test_pcos_engine_zero_is_healthy_fabrication_and_real_ml():
    """Verify PCOSEngine NEVER peeks at has_pcod to fabricate labs or fake probabilities."""
    engine = PCOSEngine()
    assert engine.ai_predictor is not None

    base = {
        "age": 25,
        "bmi": 24.0,
        "whr": 0.84,
        "pulse": 72,
        "sbp": 114,
        "dbp": 74,
        "cycle_irregular": False,
        "hirsutism": False,
        "acne": False,
    }
    res_false = engine.evaluate(profile=dict(base, has_pcod=False))
    res_true = engine.evaluate(profile=dict(base, has_pcod=True))

    # Identical clinical inputs MUST produce identical screening probability & zero fabricated labs!
    assert res_false.probability_pct == res_true.probability_pct
    for lab_key in ("lh_miu_ml", "fsh_miu_ml", "amh_ng_ml", "total_testosterone_ng_dl", "free_testosterone_pg_ml", "homa_ir"):
        assert res_false.endocrine_labs[lab_key] is None
        assert res_true.endocrine_labs[lab_key] is None
    assert res_false.ultrasound_follicle_count is None
    assert res_false.pcom_detected is None

    # HOMA-IR computed ONLY when BOTH real fasting glucose & real fasting insulin entered
    res_with_both = engine.evaluate(profile=dict(base, fasting_glucose=108.0, fasting_insulin_uIU_ml=15.0))
    assert res_with_both.endocrine_labs["homa_ir"] == round((108.0 * 15.0) / 405.0, 2)

    res_insulin_only = engine.evaluate(profile=dict(base, fasting_insulin_uIU_ml=15.0))
    assert res_insulin_only.endocrine_labs["homa_ir"] is None, "Must NEVER hardcode glucose=92.0 to compute HOMA-IR!"

    # Habit notes must NOT claim fabricated personal HRV/insulin deltas
    for habit_text in engine.DEFAULT_HABIT_IMPACTS.values():
        assert "+8.4 ms" not in habit_text
        assert "+22%" not in habit_text
        assert "+18 min" not in habit_text


def test_continuous_hpo_ode_has_zero_is_healthy_branch():
    """Verify HPO-axis RK4 ODE is one continuous model completely ignoring deprecated is_healthy flag."""
    ode = MechanisticHPOAxisODESimulator(step_size_days=0.25)

    sim_a = ode.simulate_30_days(
        fasting_glucose=105.0,
        fasting_insulin=16.0,
        resting_hr=76.0,
        stress_score=35.0,
        bmi=27.0,
        is_healthy=True,
    )
    sim_b = ode.simulate_30_days(
        fasting_glucose=105.0,
        fasting_insulin=16.0,
        resting_hr=76.0,
        stress_score=35.0,
        bmi=27.0,
        is_healthy=False,
    )
    assert sim_a.lh_concentration == sim_b.lh_concentration
    assert sim_a.progesterone_concentration == sim_b.progesterone_concentration
    assert sim_a.ovulation_occurred == sim_b.ovulation_occurred
    assert "Educational Mechanistic" in sim_a.mechanistic_explanation
