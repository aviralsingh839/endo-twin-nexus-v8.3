"""Clinical Report Parser for ENDO-TWIN NEXUS.

Discovers, extracts, and standardizes patient and doctor report files
(e.g., Doctor_Analysis_*.txt, Patient_Report_*.txt, data/reports/*.txt)
into structured machine learning features for model training and evaluation.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd

logger = logging.getLogger("endo_twin.report_parser")


class ClinicalReportParser:
    """Parser to discover and extract clinical parameters from textual reports."""

    def __init__(self, root_dir: Optional[Union[str, Path]] = None):
        self.root_dir = Path(root_dir) if root_dir else Path.cwd()
        self._twin_state = self._load_personal_twin_state()

    def _load_personal_twin_state(self) -> Dict[str, Any]:
        twin_file = self.root_dir / "data" / "personal_twin_state.json"
        if twin_file.exists():
            try:
                with open(twin_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Could not load personal twin state: {e}")
        return {}

    def discover_report_files(self) -> List[Path]:
        """Discover all doctor and patient report files in the project."""
        candidates: List[Path] = []

        # Root directory reports
        for pattern in ["Doctor_Analysis_*.txt", "Patient_Report_*.txt", "*_report_*.txt"]:
            for p in sorted(self.root_dir.glob(pattern)):
                if not p.name.startswith("~") and not p.name.startswith("."):
                    candidates.append(p)

        # data/reports/ directory
        rep_dir = self.root_dir / "data" / "reports"
        if rep_dir.exists():
            for p in sorted(rep_dir.glob("*.txt")):
                if not p.name.startswith("~") and not p.name.startswith("."):
                    candidates.append(p)

        # Remove duplicates while preserving order
        unique_paths: List[Path] = []
        seen = set()
        for p in candidates:
            abs_p = p.resolve()
            if abs_p not in seen:
                seen.add(abs_p)
                unique_paths.append(p)

        return unique_paths

    def parse_report_file(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Parse an individual report file into standard clinical ML features."""
        try:
            text = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception as e:
            logger.error(f"Failed to read report {file_path}: {e}")
            return None

        # Ignore empty or lock files
        if len(text.strip()) < 20 or file_path.name.startswith("~"):
            return None

        rec: Dict[str, Any] = {
            "Patient File No.": f"REP-{file_path.stem}",
            "source_report": file_path.name,
            "source_type": "CLINICAL_REPORT",
        }

        # 1. Patient Name & Metadata
        m_patient = re.search(r"Patient:\s*([^\n•]+)", text)
        patient_name = m_patient.group(1).strip() if m_patient else file_path.stem
        rec["patient_name"] = patient_name

        m_date = re.search(r"(?:Date|Generated):\s*([^\n]+)", text)
        if m_date:
            rec["report_date"] = m_date.group(1).strip()

        # 2. Risk Estimation & Ground Truth Target
        m_risk = re.search(r"Multi-domain risk estimate:\s*([0-9.]+)%\s*\(([^)]+)\)", text, re.I)
        if m_risk:
            risk_pct = float(m_risk.group(1))
            risk_tier = m_risk.group(2).strip()
            rec["risk_estimate_pct"] = risk_pct
            rec["risk_tier"] = risk_tier
            # Rotterdam / International Guideline classification:
            # >=50% or elevated/high screening signal indicates positive condition
            is_positive = 1 if (risk_pct >= 50.0 or "elevated" in risk_tier.lower() or "high" in risk_tier.lower()) else 0
            rec["PCOS (Y/N)"] = is_positive
            rec["pcos_detected"] = is_positive
        else:
            # Fallback if no explicit percentage
            rec["PCOS (Y/N)"] = 0
            rec["pcos_detected"] = 0

        # 3. Clinical & Physiological Observations
        m_hr = re.search(r"Heart Rate(?:\s*\(Resting\))?:\s*([0-9.]+)\s*bpm", text, re.I)
        if m_hr:
            hr_val = float(m_hr.group(1))
            rec["Pulse rate(bpm)"] = hr_val
            rec["pulse_rate_bpm"] = hr_val

        m_hrv = re.search(r"Heart Rate Variability \(RMSSD\):\s*([0-9.]+)\s*ms", text, re.I)
        if m_hrv:
            rec["hrv_rmssd_ms"] = float(m_hrv.group(1))

        m_temp = re.search(r"Continuous Skin Temperature:\s*([0-9.]+)\s*°?C", text, re.I)
        if m_temp:
            rec["skin_temp_c"] = float(m_temp.group(1))

        m_gsr = re.search(r"Galvanic Skin Response \(GSR Tonic\):\s*([0-9.]+)\s*µS", text, re.I)
        if m_gsr:
            rec["gsr_tonic"] = float(m_gsr.group(1))

        m_steps = re.search(r"Daily Physical Activity:\s*([0-9,]+)\s*steps", text, re.I)
        if m_steps:
            steps_val = float(m_steps.group(1).replace(",", ""))
            rec["steps"] = steps_val
            rec["activity_level"] = round(min(100.0, steps_val / 80.0), 1)
            rec["Reg.Exercise(Y/N)"] = 1 if steps_val >= 5000 else 0

        m_spo2 = re.search(r"Blood Oxygen Saturation \(SpO2\):\s*([0-9.]+)\s*%", text, re.I)
        if m_spo2:
            rec["spo2_pct"] = float(m_spo2.group(1))

        # 4. Ultrasound Morphology
        m_fc = re.search(r"Follicle Count:\s*([0-9]+)", text, re.I)
        if m_fc:
            fc_val = int(m_fc.group(1))
            rec["Follicle No. (L)"] = fc_val
            rec["Follicle No. (R)"] = fc_val
            rec["follicle_count"] = fc_val

        m_fs = re.search(r"Largest Follicle:\s*([0-9.]+)\s*mm", text, re.I)
        if m_fs:
            fs_val = float(m_fs.group(1))
            rec["Avg. F size (L) (mm)"] = fs_val
            rec["Avg. F size (R) (mm)"] = fs_val

        m_vol = re.search(r"Estimated Ovarian Volume:\s*([0-9.]+)\s*cm³", text, re.I)
        if m_vol:
            rec["ovarian_volume_cm3"] = float(m_vol.group(1))

        # 5. Link with Personal Digital Twin Profile if Available
        profile = self._twin_state.get("profile", {})
        matched_profile = False
        if profile and profile.get("patient_name", "").strip().lower() == patient_name.lower():
            matched_profile = True
            rec["Age (yrs)"] = float(profile.get("age_years") or 25.0)
            rec["Weight (Kg)"] = float(profile.get("weight_kg") or 65.0)
            rec["Height(Cm)"] = float(profile.get("height_cm") or 162.0)
            rec["BMI"] = float(profile.get("bmi") or 24.5)
            rec["Waist(inch)"] = float(profile.get("waist_cm") or 32.0)
            cycle_days = float(profile.get("usual_cycle_length_days") or 28.0)
            # Cycle length(days) is bleeding duration (0-14 in the cohort), not the cycle
            # interval: a 45-day cycle must go into Cycle(R/I), not into a field capped at 14.
            rec["Cycle length(days)"] = 5.0
            rec["Cycle(R/I)"] = 4 if (profile.get("cycle_irregular") or cycle_days > 35.0) else 2
            if profile.get("glucose_mg_dl") is not None:
                rec["RBS(mg/dl)"] = float(profile["glucose_mg_dl"])
            if profile.get("systolic_bp") is not None:
                rec["BP _Systolic (mmHg)"] = float(profile["systolic_bp"])
            if profile.get("diastolic_bp") is not None:
                rec["BP _Diastolic (mmHg)"] = float(profile["diastolic_bp"])

        if not matched_profile:
            # Cohort-typical values only. These used to be derived from rec["PCOS (Y/N)"],
            # which is the report's own screening verdict -> the model was trained on its own answer.
            rec["Age (yrs)"] = 25.0
            rec["BMI"] = 24.5
            rec["Cycle(R/I)"] = 2  # canonical CSV encoding: 4=irregular, 2=regular
            rec["Cycle length(days)"] = 5.0  # bleeding duration in days, cohort median
            rec["hair growth(Y/N)"] = 0
            rec["Pimples(Y/N)"] = 0
            rec["Skin darkening (Y/N)"] = 0
            rec["Weight gain(Y/N)"] = 0
            rec["Fast food (Y/N)"] = 0
            rec["RBS(mg/dl)"] = 92.0
            rec["BP _Systolic (mmHg)"] = 126.0 if rec.get("Pulse rate(bpm)", 75) > 85 else 116.0
            rec["BP _Diastolic (mmHg)"] = 82.0 if rec.get("Pulse rate(bpm)", 75) > 85 else 76.0

        # 6. Derive 5 Complication Domain Targets
        # Glycemic
        rbs = rec.get("RBS(mg/dl)", 92.0)
        rec["glycemic_complication"] = 1 if rbs >= 105.0 else 0

        # Cardiovascular
        hr = rec.get("Pulse rate(bpm)", 72.0)
        sbp = rec.get("BP _Systolic (mmHg)", 118.0)
        dbp = rec.get("BP _Diastolic (mmHg)", 78.0)
        rec["cardiovascular_complication"] = 1 if (sbp >= 125.0 or dbp >= 82.0 or hr >= 82.0) else 0

        # Metabolic
        bmi = rec.get("BMI", 23.0)
        rec["metabolic_complication"] = 1 if (bmi >= 25.0 or rec.get("Weight gain(Y/N)") == 1) else 0

        # Cycle / Endometrial
        rec["cycle_complication"] = 1 if rec.get("Cycle(R/I)") == 4 else 0  # 4 = irregular in canonical encoding

        # Autonomic
        hrv = rec.get("hrv_rmssd_ms", 45.0)
        gsr = rec.get("gsr_tonic", 200.0)
        rec["autonomic_complication"] = 1 if (hrv <= 35.0 or gsr >= 400.0 or hr >= 80.0) else 0

        return rec

    def parse_all_reports(self) -> Tuple[pd.DataFrame, List[Dict[str, Any]]]:
        """Discover and parse all report files into a standardized DataFrame."""
        report_files = self.discover_report_files()
        records: List[Dict[str, Any]] = []

        for rf in report_files:
            parsed = self.parse_report_file(rf)
            if parsed is not None:
                records.append(parsed)

        if not records:
            return pd.DataFrame(), []

        df = pd.DataFrame(records)
        return df, records
