"""Cost-Aware Conformal Value-of-Information (C-VoI) Stepwise PCOS Triage (V12.0).

Plain-Language Overview
-----------------------
In routine clinical practice, ordering an entire endocrine blood panel + pelvic
ultrasound for every woman who presents with mild menstrual or skin concerns is
expensive and unnecessary. Conversely, relying solely on symptom questionnaires
misses subtle phenotypes (such as Lean PCOS / Phenotype C).

This module implements and benchmarks **Conformal Value-of-Information (C-VoI)
Stepwise Triage** across all 25 outer folds (5x5 Repeated Stratified CV) of the
verified real PCOS cohort (`data/public/PCOS_data.csv`, N=541) with **zero
test-fold data leakage**:

1. **Step 1 — Free Non-Invasive Screening (Tier A, ₹0):**
   Run a fold-isolated, Platt-calibrated Split-Conformal LAC classifier using
   only symptoms, BMI/WHR, and basic vitals.
   - Patients whose 90% conformal prediction set is a singleton (`{0}` or `{1}`)
     STOP immediately at ₹0 diagnostic cost.
2. **Step 2 — Cost-Aware Next-Test Selection (ONLY for Uncertain `{0, 1}`):**
   Using strictly the training-fold calibration split (never touching test rows),
   we estimate each candidate test's **Conformal Value-of-Information per Rupee**:
       C-VoI(test) = P(resolves `{0,1}` to singleton | Tier A uncertain) / (Cost_INR / 1000)
   Candidate follow-up tests (configurable Indian lab/imaging costs):
     - `amh_only`          : Tier A + Serum AMH (~₹1,200)
     - `lh_fsh`            : Tier A + Serum LH & FSH (~₹900)
     - `full_blood_panel`  : Tier A + Full 7-marker Blood Panel (~₹2,800)
     - `pelvic_ultrasound` : Tier A + Pelvic Ultrasound Follicles/Endometrium (~₹1,500)
   The top-ranked test by C-VoI/₹ is ordered first for uncertain patients.
3. **Step 3 — Safety Escalation (if STILL `{0, 1}`):**
   Only patients who remain uncertain after Step 2 escalate to the remaining
   tests of Full Workup (Tier C), paying only the incremental cost not yet spent.

Research / risk-screening prototype ONLY — not a clinical diagnostic device.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier, VotingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import RepeatedStratifiedKFold, train_test_split

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.endo_twin.uncertainty.general_uncertainty import ConformalClinicalClassifier
from src.evaluation.clinical_preprocessor import (
    TIER_A_FEATURES,
    TIER_B_LABS,
    TIER_C_ULTRASOUND,
)
from src.evaluation.honest_eval import (
    build_clinical_pipeline,
    calculate_clinical_metrics,
    run_subgroup_fairness_audit,
    verify_real_data_provenance,
)

# Realistic Indian diagnostic test costs (INR ₹), easily configurable by caller
DEFAULT_INDIAN_TEST_COSTS_INR: Dict[str, float] = {
    "tier_a": 0.0,              # Non-invasive questionnaire + BMI/WHR + BP/Pulse
    "lh_fsh": 900.0,            # Serum LH + FSH (~₹450 each)
    "amh_only": 1200.0,         # Serum Anti-Müllerian Hormone
    "pelvic_ultrasound": 1500.0,  # Pelvic / TVUS ovarian morphology scan
    "full_blood_panel": 2800.0,   # AMH + LH + FSH + TSH + PRL + RBS + Vit D3
    "full_workup": 4300.0,        # Full Blood Panel (₹2,800) + Pelvic Ultrasound (₹1,500)
}

CANDIDATE_PANELS: Dict[str, List[str]] = {
    "tier_a": list(TIER_A_FEATURES),
    "amh_only": list(TIER_A_FEATURES) + ["AMH(ng/mL)"],
    "lh_fsh": list(TIER_A_FEATURES) + ["LH(mIU/mL)", "FSH(mIU/mL)"],
    "full_blood_panel": list(TIER_A_FEATURES) + list(TIER_B_LABS),
    "pelvic_ultrasound": list(TIER_A_FEATURES) + list(TIER_C_ULTRASOUND),
    "full_workup": list(TIER_A_FEATURES) + list(TIER_B_LABS) + list(TIER_C_ULTRASOUND),
}

STEP2_CANDIDATES: Tuple[str, ...] = ("amh_only", "lh_fsh", "full_blood_panel", "pelvic_ultrasound")


def _build_triage_base_estimator(random_state: int = 42) -> VotingClassifier:
    """Fast, well-calibrated ensemble suited for 150+ fold-isolated conformal fits."""
    return VotingClassifier(
        estimators=[
            ("rf", RandomForestClassifier(n_estimators=100, max_depth=8, class_weight="balanced", random_state=random_state, n_jobs=1)),
            ("et", ExtraTreesClassifier(n_estimators=100, max_depth=9, class_weight="balanced", random_state=random_state, n_jobs=1)),
            ("lr", LogisticRegression(C=0.8, max_iter=2000, class_weight="balanced", random_state=random_state)),
        ],
        voting="soft",
        weights=[2.0, 1.8, 1.4],
    )


def _fit_panel_conformal(
    X_tr_df: pd.DataFrame,
    y_tr: np.ndarray,
    features: List[str],
    confidence_level: float,
    random_state: int,
) -> ConformalClinicalClassifier:
    """Fit a fold-isolated calibrated Split-Conformal LAC classifier for one test panel."""
    pipe = build_clinical_pipeline(features, _build_triage_base_estimator(random_state=random_state))
    clf = ConformalClinicalClassifier(
        base_estimator=pipe,
        calibration_method="sigmoid",
        confidence_level=confidence_level,
        random_state=random_state,
    )
    clf.fit(X_tr_df[features], y_tr)
    return clf


def _rank_candidates_on_training_fold(
    X_tr_df: pd.DataFrame,
    y_tr: np.ndarray,
    costs_inr: Dict[str, float],
    confidence_level: float,
    random_state: int,
) -> Tuple[List[Dict[str, Any]], str]:
    """Estimate C-VoI (uncertainty resolution per ₹1,000) strictly inside the training fold.

    Splits `X_tr_df` into an inner fit set (70%) and inner VoI validation set (30%) so
    candidate test rankings never touch outer test data.
    """
    idx = np.arange(len(y_tr))
    in_fit, in_val = train_test_split(idx, test_size=0.30, stratify=y_tr, random_state=random_state)
    X_fit, y_fit = X_tr_df.iloc[in_fit], y_tr[in_fit]
    X_val = X_tr_df.iloc[in_val]

    clf_a = _fit_panel_conformal(X_fit, y_fit, CANDIDATE_PANELS["tier_a"], confidence_level, random_state)
    res_a = clf_a.predict_conformal(X_val[CANDIDATE_PANELS["tier_a"]])
    uncertain_mask = np.array([len(r.prediction_set) != 1 for r in res_a], dtype=bool)

    rankings: List[Dict[str, Any]] = []
    for cand in STEP2_CANDIDATES:
        feats = CANDIDATE_PANELS[cand]
        clf_c = _fit_panel_conformal(X_fit, y_fit, feats, confidence_level, random_state)
        res_c = clf_c.predict_conformal(X_val[feats])

        if np.any(uncertain_mask):
            resolved = [int(len(res_c[i].prediction_set) == 1) for i in np.where(uncertain_mask)[0]]
            resolve_rate = float(np.mean(resolved))
        else:
            resolve_rate = 0.0

        cost = float(costs_inr[cand])
        voi_per_1k = resolve_rate / max(cost / 1000.0, 1e-6)
        rankings.append({
            "test_panel": cand,
            "cost_inr": cost,
            "uncertain_resolved_rate": resolve_rate,
            "c_voi_per_1000_inr": voi_per_1k,
        })

    rankings.sort(key=lambda r: r["c_voi_per_1000_inr"], reverse=True)
    return rankings, rankings[0]["test_panel"]


def _incremental_cost_to_full_workup(step2_panel: str, costs_inr: Dict[str, float]) -> float:
    """Compute remaining INR cost to complete Full Workup after Step 2 panel (no double-charging)."""
    full_cost = float(costs_inr["full_workup"])
    paid = float(costs_inr[step2_panel])
    return max(0.0, full_cost - paid)


def _participant_bootstrap_bounds(
    records: Dict[str, Dict[str, List[Any]]],
    policy: str,
    confidence_level: float = 0.90,
    n_boot: int = 1000,
    random_state: int = 42,
) -> Dict[str, float]:
    """One-sided 95% lower confidence bound on coverage, resampling PARTICIPANTS not rows.

    Every participant appears once per CV repeat (5x), so row-wise bootstrapping would
    understate the CI. Clustering by participant keeps the repeat structure intact.
    """
    rec = records[policy]
    ids = np.asarray(rec["ids"])
    covered = np.array([int(yt in ps) for yt, ps in zip(rec["y_true"], rec["pred_sets"])], dtype=float)
    abstained = np.array([int(len(ps) != 1) for ps in rec["pred_sets"]], dtype=float)
    costs = np.asarray(rec["costs"], dtype=float)

    uniq = np.unique(ids)
    rows_by_pid = {pid: np.flatnonzero(ids == pid) for pid in uniq}
    rng = np.random.RandomState(random_state)
    cov_draws, abst_draws, cost_draws = [], [], []
    for _ in range(n_boot):
        draw = rng.choice(uniq, size=len(uniq), replace=True)
        rows = np.concatenate([rows_by_pid[pid] for pid in draw])
        cov_draws.append(covered[rows].mean())
        abst_draws.append(abstained[rows].mean())
        cost_draws.append(costs[rows].mean())

    q_low = (1.0 - confidence_level) / 2.0  # 0.05: one-sided 95% bound at alpha=0.10
    q_high = 1.0 - q_low
    return {
        "coverage_lcb": round(float(np.quantile(cov_draws, q_low)), 4),
        "coverage_ucb": round(float(np.quantile(cov_draws, q_high)), 4),
        "abstain_ucb": round(float(np.quantile(abst_draws, q_high)), 4),
        "cost_ucb_inr": round(float(np.quantile(cost_draws, q_high)), 1),
    }


def build_exact_replay_pareto_audit(
    records: Dict[str, Dict[str, List[Any]]],
    strategy_summary: Dict[str, Any],
    confidence_level: float = 0.90,
    min_coverage_lcb: float = 0.88,
    max_abstain: float = 0.25,
    min_sensitivity: float = 0.60,
    max_ece: float = 0.10,
) -> Dict[str, Any]:
    """Replay every policy on the SAME frozen folds and pick the cheapest gate-passing one.

    Full observation (all 541 patients have Tier A+B+C) makes this exact: no propensity
    model and no importance weighting are needed to evaluate an adaptive policy.
    """
    policies = []
    for name, summary in strategy_summary.items():
        bounds = _participant_bootstrap_bounds(records, name, confidence_level)
        passed = (
            bounds["coverage_lcb"] >= min_coverage_lcb
            and summary["final_abstain_rate"] <= max_abstain
            and summary["sensitivity_at_90_specificity"] >= min_sensitivity
            and summary["ece"] <= max_ece
        )
        policies.append({
            "policy": name,
            "mean_cost_inr": summary["mean_cost_inr"],
            "cost_saved_pct": summary["cost_saved_pct"],
            "coverage": summary["empirical_conformal_coverage"],
            **bounds,
            "abstain": summary["final_abstain_rate"],
            "sensitivity_at_90_specificity": summary["sensitivity_at_90_specificity"],
            "ece": summary["ece"],
            "passes_gate": bool(passed),
        })

    frontier = [
        p["policy"] for p in policies
        if not any(
            (q["mean_cost_inr"] <= p["mean_cost_inr"] and q["coverage_lcb"] >= p["coverage_lcb"])
            and (q["mean_cost_inr"] < p["mean_cost_inr"] or q["coverage_lcb"] > p["coverage_lcb"])
            for q in policies
        )
    ]
    eligible = sorted((p for p in policies if p["passes_gate"]), key=lambda p: p["mean_cost_inr"])
    return {
        "protocol": "Exact policy replay on frozen 25-fold models; participant-clustered bootstrap, 1000 draws",
        "selection_rule": (
            f"cheapest policy with coverage_lcb>={min_coverage_lcb}, abstain<={max_abstain}, "
            f"sens@90%spec>={min_sensitivity}, ece<={max_ece}"
        ),
        "policies": policies,
        "pareto_frontier": frontier,
        "selected_policy": eligible[0]["policy"] if eligible else "NOT VALIDATED",
        "verdict": "PASS" if eligible else "NOT VALIDATED",
    }


def run_conformal_voi_triage_benchmark(
    data_path: Path = ROOT / "data" / "public" / "PCOS_data.csv",
    output_json_path: Optional[Path] = ROOT / "models" / "trained" / "conformal_voi_triage.json",
    test_costs_inr: Optional[Dict[str, float]] = None,
    n_splits: int = 5,
    n_repeats: int = 5,
    confidence_level: float = 0.90,
    random_state: int = 42,
) -> Dict[str, Any]:
    """Run leakage-free 5x5 CV benchmark comparing Always Full Workup, Random Escalation, and C-VoI Triage."""
    costs = dict(DEFAULT_INDIAN_TEST_COSTS_INR)
    if test_costs_inr:
        costs.update({k: float(v) for k, v in test_costs_inr.items()})

    df = pd.read_csv(data_path)
    df.columns = [str(c).strip() for c in df.columns]
    verify_real_data_provenance(df)
    y = df["PCOS (Y/N)"].astype(int).to_numpy()
    dataset_sha256 = hashlib.sha256(data_path.read_bytes()).hexdigest()

    rskf = RepeatedStratifiedKFold(n_splits=n_splits, n_repeats=n_repeats, random_state=random_state)
    rng = np.random.RandomState(random_state)

    strategies = ("always_full_workup", "random_escalation", "conformal_voi_stepwise_triage", "tier_a_only")
    records: Dict[str, Dict[str, List[Any]]] = {
        s: {"ids": [], "y_true": [], "y_prob": [], "pred_sets": [], "costs": [], "steps_used": []}
        for s in strategies
    }
    candidate_stats: Dict[str, List[Dict[str, float]]] = {c: [] for c in STEP2_CANDIDATES}
    step2_winner_counts: Dict[str, int] = {c: 0 for c in STEP2_CANDIDATES}
    t0 = time.time()

    alpha_total = 1.0 - confidence_level
    # Bonferroni / Union-Bound alpha-spending across 3 sequential triage stages:
    # P(miscoverage) <= alpha_1 + alpha_2 + alpha_3 = alpha_total -> guarantees >= (1 - alpha_total) coverage!
    conf_stage1 = 1.0 - (0.50 * alpha_total)  # 0.95 when target=0.90
    conf_stage2 = 1.0 - (0.30 * alpha_total)  # 0.97 when target=0.90
    conf_stage3 = 1.0 - (0.20 * alpha_total)  # 0.98 when target=0.90

    for fold_idx, (tr_idx, te_idx) in enumerate(rskf.split(df, y), start=1):
        X_tr_df, y_tr = df.iloc[tr_idx], y[tr_idx]
        X_te_df, y_te = df.iloc[te_idx], y[te_idx]

        # 1. Rank Step-2 candidate follow-up tests strictly inside training fold (zero test leakage)
        fold_rankings, best_step2 = _rank_candidates_on_training_fold(
            X_tr_df, y_tr, costs, conf_stage1, random_state + fold_idx
        )
        step2_winner_counts[best_step2] += 1
        for entry in fold_rankings:
            candidate_stats[entry["test_panel"]].append(entry)

        # 2. Fit outer-fold Split-Conformal classifiers:
        #    - Single-stage baselines at nominal confidence_level (0.90)
        #    - Multi-stage C-VoI stages using exact Union-Bound alpha-spending
        clf_a = _fit_panel_conformal(X_tr_df, y_tr, CANDIDATE_PANELS["tier_a"], confidence_level, random_state + fold_idx)
        clf_full = _fit_panel_conformal(X_tr_df, y_tr, CANDIDATE_PANELS["full_workup"], confidence_level, random_state + fold_idx)

        clf_a_s1 = _fit_panel_conformal(X_tr_df, y_tr, CANDIDATE_PANELS["tier_a"], conf_stage1, random_state + fold_idx)
        clf_s2 = _fit_panel_conformal(X_tr_df, y_tr, CANDIDATE_PANELS[best_step2], conf_stage2, random_state + fold_idx)
        clf_full_s3 = _fit_panel_conformal(X_tr_df, y_tr, CANDIDATE_PANELS["full_workup"], conf_stage3, random_state + fold_idx)

        res_a = clf_a.predict_conformal(X_te_df[CANDIDATE_PANELS["tier_a"]])
        res_full = clf_full.predict_conformal(X_te_df[CANDIDATE_PANELS["full_workup"]])

        res_a_s1 = clf_a_s1.predict_conformal(X_te_df[CANDIDATE_PANELS["tier_a"]])
        res_s2 = clf_s2.predict_conformal(X_te_df[CANDIDATE_PANELS[best_step2]])
        res_full_s3 = clf_full_s3.predict_conformal(X_te_df[CANDIDATE_PANELS["full_workup"]])

        # Match escalation count fairly for Random Escalation baseline
        n_test = len(te_idx)
        cvoi_uncertain_flags = [len(res_a_s1[i].prediction_set) != 1 for i in range(n_test)]
        n_escalated = sum(cvoi_uncertain_flags)
        rand_escalate_idx = set(rng.choice(n_test, size=n_escalated, replace=False).tolist()) if n_escalated > 0 else set()

        for i in range(n_test):
            pid = int(te_idx[i])
            yt = int(y_te[i])

            # Strategy A: Always Full Workup (Tier C for everyone)
            records["always_full_workup"]["ids"].append(pid)
            records["always_full_workup"]["y_true"].append(yt)
            records["always_full_workup"]["y_prob"].append(res_full[i].calibrated_probability)
            records["always_full_workup"]["pred_sets"].append(res_full[i].prediction_set)
            records["always_full_workup"]["costs"].append(costs["full_workup"])
            records["always_full_workup"]["steps_used"].append("full_workup")

            # Strategy B: Tier A Only (₹0 non-invasive screening reference)
            records["tier_a_only"]["ids"].append(pid)
            records["tier_a_only"]["y_true"].append(yt)
            records["tier_a_only"]["y_prob"].append(res_a[i].calibrated_probability)
            records["tier_a_only"]["pred_sets"].append(res_a[i].prediction_set)
            records["tier_a_only"]["costs"].append(costs["tier_a"])
            records["tier_a_only"]["steps_used"].append("tier_a")

            # Strategy C: Random Escalation (same escalation fraction as C-VoI, chosen randomly instead of by uncertainty)
            if i in rand_escalate_idx:
                r_prob, r_set, r_cost, r_step = (
                    res_full[i].calibrated_probability,
                    res_full[i].prediction_set,
                    costs["full_workup"],
                    "random_full_workup",
                )
            else:
                r_prob, r_set, r_cost, r_step = (
                    res_a[i].calibrated_probability,
                    res_a[i].prediction_set,
                    costs["tier_a"],
                    "tier_a",
                )
            records["random_escalation"]["ids"].append(pid)
            records["random_escalation"]["y_true"].append(yt)
            records["random_escalation"]["y_prob"].append(r_prob)
            records["random_escalation"]["pred_sets"].append(r_set)
            records["random_escalation"]["costs"].append(r_cost)
            records["random_escalation"]["steps_used"].append(r_step)

            # Strategy D: Conformal-VoI Stepwise Triage (with Union-Bound alpha-spending)
            if len(res_a_s1[i].prediction_set) == 1:
                # Confident {0} or {1} at Stage-1 Tier A -> STOP immediately (₹0!)
                c_prob, c_set, c_cost, c_step = (
                    res_a_s1[i].calibrated_probability,
                    res_a_s1[i].prediction_set,
                    costs["tier_a"],
                    "step1_tier_a_stop",
                )
            else:
                # Uncertain {0, 1} -> Order top C-VoI follow-up test
                step2_cost = costs[best_step2]
                if len(res_s2[i].prediction_set) == 1:
                    c_prob, c_set, c_cost, c_step = (
                        res_s2[i].calibrated_probability,
                        res_s2[i].prediction_set,
                        step2_cost,
                        f"step2_{best_step2}_stop",
                    )
                else:
                    # Still uncertain -> complete remaining full workup (no double-charging)
                    total_c = step2_cost + _incremental_cost_to_full_workup(best_step2, costs)
                    c_prob, c_set, c_cost, c_step = (
                        res_full_s3[i].calibrated_probability,
                        res_full_s3[i].prediction_set,
                        total_c,
                        "step3_full_workup",
                    )
            records["conformal_voi_stepwise_triage"]["ids"].append(pid)
            records["conformal_voi_stepwise_triage"]["y_true"].append(yt)
            records["conformal_voi_stepwise_triage"]["y_prob"].append(c_prob)
            records["conformal_voi_stepwise_triage"]["pred_sets"].append(c_set)
            records["conformal_voi_stepwise_triage"]["costs"].append(c_cost)
            records["conformal_voi_stepwise_triage"]["steps_used"].append(c_step)

    # Summarize strategy performance (participant-aggregated AUC/Sens + fold-level Cost/Coverage)
    full_mean_cost = float(np.mean(records["always_full_workup"]["costs"]))
    strategy_summary: Dict[str, Any] = {}
    for s in strategies:
        rec = records[s]
        y_t = np.array(rec["y_true"], dtype=int)
        y_p = np.array(rec["y_prob"], dtype=float)
        psets = rec["pred_sets"]
        costs_arr = np.array(rec["costs"], dtype=float)

        unique_oof = (
            pd.DataFrame({"id": rec["ids"], "y": y_t, "p": y_p})
            .groupby("id")
            .agg({"y": "first", "p": "mean"})
        )
        clin = calculate_clinical_metrics(unique_oof["y"].to_numpy(), unique_oof["p"].to_numpy())
        emp_cov = float(np.mean([int(yt in ps) for yt, ps in zip(y_t, psets)]))
        abstain_rate = float(np.mean([int(len(ps) != 1) for ps in psets]))
        mean_cost = float(np.mean(costs_arr))
        pct_saved = ((full_mean_cost - mean_cost) / max(full_mean_cost, 1e-6)) * 100.0
        step_dist = pd.Series(rec["steps_used"]).value_counts(normalize=True).round(4).to_dict()

        strategy_summary[s] = {
            "mean_cost_inr": round(mean_cost, 1),
            "cost_saved_pct": round(pct_saved, 1),
            "empirical_conformal_coverage": round(emp_cov, 4),
            "meets_coverage_target": bool(emp_cov >= confidence_level - 0.015),
            "final_abstain_rate": round(abstain_rate, 4),
            "roc_auc": round(clin["roc_auc"], 4),
            "pr_auc": round(clin["pr_auc"], 4),
            "sensitivity_at_90_specificity": round(clin["sensitivity_at_90_specificity"], 4),
            "brier_score": round(clin["brier_score"], 4),
            "ece": round(clin["expected_calibration_error"], 4),
            "step_distribution": step_dist,
        }

    # Summarize Step-2 candidate test C-VoI rankings across all 25 training folds
    ranked_candidates = []
    for cand in STEP2_CANDIDATES:
        entries = candidate_stats[cand]
        ranked_candidates.append({
            "test_panel": cand,
            "cost_inr": costs[cand],
            "mean_uncertain_resolved_rate": round(float(np.mean([e["uncertain_resolved_rate"] for e in entries])), 4),
            "mean_c_voi_per_1000_inr": round(float(np.mean([e["c_voi_per_1000_inr"] for e in entries])), 4),
            "times_selected_rank1": int(step2_winner_counts[cand]),
        })
    ranked_candidates.sort(key=lambda x: x["mean_c_voi_per_1000_inr"], reverse=True)

    # Subgroup fairness audit on C-VoI Stepwise Triage
    cvoi_rec = records["conformal_voi_stepwise_triage"]
    subgroup_audit = run_subgroup_fairness_audit(
        df=df,
        participant_indices=cvoi_rec["ids"],
        y_true_oof=np.array(cvoi_rec["y_true"], dtype=int),
        y_prob_oof=np.array(cvoi_rec["y_prob"], dtype=float),
        pred_sets_oof=cvoi_rec["pred_sets"],
        target_coverage=confidence_level,
    )

    patient_records = {
        name: {
            "ids": [int(i) for i in rec["ids"]],
            "y": [int(v) for v in rec["y_true"]],
            "covered": [int(v in ps) for v, ps in zip(rec["y_true"], rec["pred_sets"])],
            "abstain": [int(len(ps) != 1) for ps in rec["pred_sets"]],
            "cost_inr": [float(c) for c in rec["costs"]],
            "step": list(rec["steps_used"]),
        }
        for name, rec in records.items()
    }
    pareto_audit = build_exact_replay_pareto_audit(records, strategy_summary, confidence_level)

    output = {
        "protocol": {
            "name": "Cost-Aware Conformal Value-of-Information (C-VoI) Stepwise PCOS Triage",
            "dataset_path": str(data_path.resolve()),
            "dataset_sha256": dataset_sha256,
            "total_real_patients": int(len(df)),
            "cv_folds": int(n_splits * n_repeats),
            "nominal_conformal_coverage": confidence_level,
            "test_costs_inr": costs,
            "runtime_seconds": round(time.time() - t0, 2),
        },
        "candidate_followup_ranking": ranked_candidates,
        "strategy_comparison": strategy_summary,
        "cvoi_subgroup_fairness_audit": subgroup_audit,
        "exact_replay_pareto_audit": pareto_audit,
        "patient_records": patient_records,
        "disclaimer": (
            "Research triage simulation replaying the public Kaggle PCOS cohort "
            "(data/public/PCOS_data.csv, N=541, Kerala, India); prospective external validation "
            "required before any clinical deployment."
        ),
    }

    if output_json_path is not None:
        output_json_path.parent.mkdir(parents=True, exist_ok=True)
        output_json_path.write_text(json.dumps(output, indent=2), encoding="utf-8")

    return output


def format_triage_comparison_table(benchmark: Dict[str, Any]) -> str:
    """Format a plain-English Markdown comparison table for reports and terminal output."""
    sc = benchmark["strategy_comparison"]
    lines = [
        "| Strategy | Mean Cost (₹) | Cost Saved (%) | Conformal Coverage | Abstain Rate | ROC-AUC | Sens@90%Spec |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    labels = {
        "always_full_workup": "Always Full Workup (Tier C)",
        "random_escalation": "Random Escalation (Matched N)",
        "conformal_voi_stepwise_triage": "**Conformal-VoI Stepwise Triage**",
        "tier_a_only": "Tier-A Only (₹0 Reference)",
    }
    for key in ("always_full_workup", "random_escalation", "conformal_voi_stepwise_triage", "tier_a_only"):
        m = sc[key]
        lines.append(
            f"| {labels[key]} | ₹{m['mean_cost_inr']:,.0f} | {m['cost_saved_pct']:.1f}% | "
            f"{m['empirical_conformal_coverage']*100:.1f}% | {m['final_abstain_rate']*100:.1f}% | "
            f"{m['roc_auc']:.4f} | {m['sensitivity_at_90_specificity']:.4f} |"
        )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Run Cost-Aware Conformal-VoI Stepwise PCOS Triage Benchmark (5x5 CV).")
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "public" / "PCOS_data.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "models" / "trained" / "conformal_voi_triage.json")
    parser.add_argument("--splits", type=int, default=5)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--coverage", type=float, default=0.90)
    args = parser.parse_args()

    res = run_conformal_voi_triage_benchmark(
        data_path=args.data,
        output_json_path=args.output,
        n_splits=args.splits,
        n_repeats=args.repeats,
        confidence_level=args.coverage,
    )
    print("\n=== CONFORMAL-VoI STEPWISE TRIAGE BENCHMARK (5x5 CV, N=541 REAL PATIENTS) ===")
    print(format_triage_comparison_table(res))
    print("\nRanked Step-2 Follow-Up Tests (by Uncertainty Resolution per ₹1,000):")
    for r in res["candidate_followup_ranking"]:
        print(
            f"  • {r['test_panel']:<18} Cost=₹{r['cost_inr']:>5.0f} | "
            f"Resolves={r['mean_uncertain_resolved_rate']*100:5.1f}% of Tier-A uncertain | "
            f"C-VoI={r['mean_c_voi_per_1000_inr']:.3f}/₹1k | Rank-1 in {r['times_selected_rank1']}/25 folds"
        )
    print(f"\nExported benchmark JSON: {args.output}")


if __name__ == "__main__":
    main()
