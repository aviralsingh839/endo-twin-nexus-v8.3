"""Real disease-branch AI layer for the Stitch workstation.

Every payload here comes from the actual engines in ``src/disease_branches`` running on
the patient's stored profile plus whatever live telemetry exists. Nothing is invented:
fields the patient has not entered are reported as missing, and the PCOS conformal
verdict (including abstain) is passed through untouched.
"""
from __future__ import annotations

import dataclasses
from typing import Any, Dict, List, Optional

ORIGIN = "ENDO-TWIN NEXUS · research prototype, not a medical device"

# Branch → editable clinical inputs. Keys are the exact keys the engines read.
FIELD_SCHEMA: Dict[str, List[Dict[str, Any]]] = {
    "pcos": [
        {"key": "age_years", "label": "Age", "unit": "yrs", "min": 12, "max": 60, "step": 1},
        {"key": "bmi", "label": "BMI", "unit": "kg/m²", "min": 12, "max": 60, "step": 0.1},
        {"key": "cycle_length", "label": "Cycle length", "unit": "days", "min": 15, "max": 180, "step": 1},
        {"key": "cycle_day", "label": "Current cycle day", "unit": "day", "min": 1, "max": 180, "step": 1},
        {"key": "waist_hip_ratio", "label": "Waist : hip ratio", "unit": "ratio", "min": 0.5, "max": 1.5, "step": 0.01},
        {"key": "lh_miu_ml", "label": "LH", "unit": "mIU/mL", "min": 0, "max": 100, "step": 0.1},
        {"key": "fsh_miu_ml", "label": "FSH", "unit": "mIU/mL", "min": 0, "max": 100, "step": 0.1},
        {"key": "serum_testosterone_ng_dl", "label": "Total testosterone", "unit": "ng/dL", "min": 0, "max": 300, "step": 0.1},
        {"key": "free_testosterone_pg_ml", "label": "Free testosterone", "unit": "pg/mL", "min": 0, "max": 50, "step": 0.01},
        {"key": "dhea_s_ug_dl", "label": "DHEA-S", "unit": "µg/dL", "min": 0, "max": 800, "step": 1},
        {"key": "amh_ng_ml", "label": "AMH", "unit": "ng/mL", "min": 0, "max": 25, "step": 0.01},
        {"key": "shbg_nmol_l", "label": "SHBG", "unit": "nmol/L", "min": 0, "max": 300, "step": 0.1},
        {"key": "fasting_glucose", "label": "Fasting glucose", "unit": "mg/dL", "min": 40, "max": 400, "step": 1},
        {"key": "fasting_insulin_uIU_ml", "label": "Fasting insulin", "unit": "µIU/mL", "min": 0, "max": 200, "step": 0.1},
        {"key": "hair_growth", "label": "Hirsutism (clinical)", "type": "bool"},
        {"key": "skin_darkening", "label": "Acanthosis nigricans", "type": "bool"},
        {"key": "pimples", "label": "Acne", "type": "bool"},
        {"key": "weight_gain", "label": "Unexplained weight gain", "type": "bool"},
    ],
    "endometriosis": [
        {"key": "dysmenorrhea_vas", "label": "Period pain", "unit": "VAS 0-10", "min": 0, "max": 10, "step": 1},
        {"key": "dyspareunia_vas", "label": "Deep intercourse pain", "unit": "VAS 0-10", "min": 0, "max": 10, "step": 1},
        {"key": "dyschezia_vas", "label": "Bowel-movement pain", "unit": "VAS 0-10", "min": 0, "max": 10, "step": 1},
        {"key": "chronic_pelvic_pain_vas", "label": "Chronic pelvic pain", "unit": "VAS 0-10", "min": 0, "max": 10, "step": 1},
        {"key": "ca125_u_ml", "label": "CA-125", "unit": "U/mL", "min": 0, "max": 1000, "step": 0.1},
        {"key": "hs_crp_mg_l", "label": "hs-CRP", "unit": "mg/L", "min": 0, "max": 200, "step": 0.1},
        {"key": "has_endo", "label": "Surgically confirmed endometriosis", "type": "bool"},
        {"key": "hormonal_therapy", "label": "On hormonal therapy", "type": "bool"},
    ],
    "diabetes": [
        {"key": "bmi", "label": "BMI", "unit": "kg/m²", "min": 12, "max": 60, "step": 0.1},
        {"key": "fasting_glucose_mg_dl", "label": "Fasting glucose", "unit": "mg/dL", "min": 40, "max": 500, "step": 1},
        {"key": "postprandial_glucose_mg_dl", "label": "Post-prandial glucose", "unit": "mg/dL", "min": 40, "max": 600, "step": 1},
        {"key": "fasting_insulin", "label": "Fasting insulin", "unit": "µIU/mL", "min": 0, "max": 200, "step": 0.1},
        {"key": "hdl_mg_dl", "label": "HDL", "unit": "mg/dL", "min": 10, "max": 150, "step": 1},
        {"key": "triglycerides_mg_dl", "label": "Triglycerides", "unit": "mg/dL", "min": 20, "max": 900, "step": 1},
    ],
    "autonomic_pots": [
        {"key": "supine_hr_bpm", "label": "Supine HR", "unit": "bpm", "min": 30, "max": 150, "step": 1},
        {"key": "standing_hr_bpm", "label": "Standing HR (10 min)", "unit": "bpm", "min": 30, "max": 200, "step": 1},
        {"key": "resting_hr_bpm", "label": "Resting HR", "unit": "bpm", "min": 30, "max": 150, "step": 1},
        {"key": "resting_sbp", "label": "Resting systolic BP", "unit": "mmHg", "min": 60, "max": 220, "step": 1},
        {"key": "standing_sbp", "label": "Standing systolic BP", "unit": "mmHg", "min": 60, "max": 220, "step": 1},
        {"key": "daily_fluid_liters", "label": "Daily fluid intake", "unit": "L", "min": 0, "max": 10, "step": 0.1},
        {"key": "daily_sodium_grams", "label": "Daily sodium", "unit": "g", "min": 0, "max": 20, "step": 0.1},
    ],
    "thyroid": [
        {"key": "tsh", "label": "TSH", "unit": "mIU/L", "min": 0, "max": 100, "step": 0.01},
        {"key": "free_t3", "label": "Free T3", "unit": "pg/mL", "min": 0, "max": 20, "step": 0.01},
        {"key": "free_t4", "label": "Free T4", "unit": "ng/dL", "min": 0, "max": 10, "step": 0.01},
        {"key": "morning_bbt_c", "label": "Morning basal temp", "unit": "°C", "min": 34, "max": 40, "step": 0.01},
        {"key": "tpo_antibodies_iu_ml", "label": "Anti-TPO", "unit": "IU/mL", "min": 0, "max": 5000, "step": 1},
        {"key": "bmi", "label": "BMI", "unit": "kg/m²", "min": 12, "max": 60, "step": 0.1},
        {"key": "cold_intolerance_vas", "label": "Cold intolerance", "unit": "VAS 0-10", "min": 0, "max": 10, "step": 1},
        {"key": "fatigue_vas", "label": "Fatigue", "unit": "VAS 0-10", "min": 0, "max": 10, "step": 1},
    ],
}

# result attribute → (label, unit) shown on the assessment card
METRIC_MAP: Dict[str, List[tuple]] = {
    "pcos": [
        ("probability_pct", "Screening probability", "%"),
        ("rotterdam_criteria_met", "Rotterdam criteria met", "of 3"),
        ("phenotype", "Phenotype", ""),
        ("lh_fsh_ratio", "LH : FSH", "ratio"),
        ("expected_next_menses_day", "Next menses (in)", "days"),
        ("conformal_verdict", "Conformal verdict", ""),
    ],
    "endometriosis": [
        ("rasrm_stage", "Estimated rASRM stage", ""),
        ("overall_pain_vas", "Overall pain", "VAS"),
        ("inflammatory_flare_hazard_pct", "Flare hazard", "%"),
        ("flare_risk_tier", "Flare tier", ""),
    ],
    "diabetes": [
        ("mean_glucose_mg_dl", "Mean glucose", "mg/dL"),
        ("time_in_range_pct", "Time in range", "%"),
        ("homa_ir", "HOMA-IR", "index"),
        ("homa_ir_flag", "Insulin sensitivity", ""),
        ("cardiometabolic_risk_tier", "Cardiometabolic risk", ""),
    ],
    "autonomic_pots": [
        ("orthostatic_delta_hr_bpm", "Orthostatic ΔHR", "bpm"),
        ("diagnostic_category", "Diagnostic category", ""),
        ("autonomic_stability_score", "Autonomic stability", "%"),
    ],
    "thyroid": [
        ("morning_bbt_c", "Morning BBT", "°C"),
        ("bbt_clinical_status", "Thermal status", ""),
        ("estimated_rmr_kcal_day", "Estimated RMR", "kcal/day"),
        ("conversion_efficiency_status", "T3 conversion", ""),
        ("thyroid_homeostasis_score", "Homeostatic score", "%"),
    ],
}


_ENGINES: Dict[str, Any] = {}


def _engine(branch: str):
    """Engines are stateless inside `evaluate()`; cache the heavy model load (pcos loads an 18 MB joblib)."""
    if branch not in _ENGINES:
        _ENGINES[branch] = _build_engine(branch)
    return _ENGINES[branch]


def _build_engine(branch: str):
    if branch == "pcos":
        from src.disease_branches.pcos_engine import PCOSEngine

        return PCOSEngine()
    if branch == "endometriosis":
        from src.disease_branches.endometriosis_engine import EndometriosisEngine

        return EndometriosisEngine()
    if branch == "diabetes":
        from src.disease_branches.diabetes_engine import DiabetesEngine

        return DiabetesEngine()
    if branch == "autonomic_pots":
        from src.disease_branches.autonomic_pots_engine import AutonomicPOTSEngine

        return AutonomicPOTSEngine()
    if branch == "thyroid":
        from src.disease_branches.thyroid_engine import ThyroidEngine

        return ThyroidEngine()
    raise ValueError(f"unknown branch: {branch}")


def coerce_fields(branch: str, raw: Dict[str, Any]) -> Dict[str, Any]:
    """Keep only schema keys and clamp them to physiological ranges (no free-form JSON into engines)."""
    schema = {f["key"]: f for f in FIELD_SCHEMA.get(branch, [])}
    clean: Dict[str, Any] = {}
    for key, value in (raw or {}).items():
        spec = schema.get(key)
        if spec is None or value is None or value == "":
            continue
        if spec.get("type") == "bool":
            clean[key] = bool(value) if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes", "on")
            continue
        try:
            num = float(value)
        except (TypeError, ValueError):
            continue
        lo, hi = float(spec["min"]), float(spec["max"])
        if not (lo <= num <= hi):
            continue
        clean[key] = int(num) if float(spec["step"]) >= 1 else num
    return clean


def missing_inputs(branch: str, profile: Dict[str, Any]) -> List[str]:
    return [f["key"] for f in FIELD_SCHEMA.get(branch, []) if profile.get(f["key"]) in (None, "")]


def run_assessment(
    branch: str,
    profile: Dict[str, Any],
    telemetry: Optional[Dict[str, Any]] = None,
    history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Run the real branch engine and normalise its result for the UI."""
    prof = dict(profile or {})
    tel = {k: v for k, v in (telemetry or {}).items() if v is not None}
    engine = _engine(branch)
    kwargs: Dict[str, Any] = {}
    if branch == "pcos":
        kwargs["feature_history"] = history or None
    elif branch == "endometriosis":
        kwargs["cycle_day"] = int(prof.get("cycle_day") or 14)
    try:
        result = engine.evaluate(prof, tel, **kwargs)
    except TypeError:
        result = engine.evaluate(prof, tel)
    data = dataclasses.asdict(result) if dataclasses.is_dataclass(result) else dict(result)

    metrics = []
    for attr, label, unit in METRIC_MAP.get(branch, []):
        value = data.get(attr)
        if value is None or value == "":
            continue
        if isinstance(value, float):
            value = round(value, 1)
        metrics.append({"label": label, "value": value, "unit": unit})

    entered = [f["key"] for f in FIELD_SCHEMA.get(branch, []) if prof.get(f["key"]) not in (None, "")]
    missing = missing_inputs(branch, prof)
    ml_used = branch == "pcos" and data.get("probability_pct") is not None

    return {
        "status": "ok",
        "branch": branch,
        "engine_version": getattr(engine, "VERSION", "unknown"),
        "basis": "calibrated_ml + guideline_rules" if ml_used else "guideline_rules",
        "inputs_entered": len(entered),
        "inputs_total": len(FIELD_SCHEMA.get(branch, [])),
        "missing_inputs": missing,
        "conformal_verdict": data.get("conformal_verdict"),
        "probability_pct": data.get("probability_pct"),
        "risk_tier": data.get("risk_tier") or data.get("flare_risk_tier") or data.get("cardiometabolic_risk_tier")
        or data.get("diagnostic_category") or data.get("bbt_clinical_status"),
        "metrics": metrics,
        "recommendation": data.get("clinical_recommendation") or "",
        "computed_ms": round(float(data.get("calculation_time_ms") or 0.0), 1),
        "disclaimer": ORIGIN,
    }
