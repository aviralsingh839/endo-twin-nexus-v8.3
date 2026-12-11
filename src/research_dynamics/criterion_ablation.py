"""Pre-registered criterion-wise leakage ablation for Tier A (V12.1).

See docs/PREREGISTRATION_CRITERION_ABLATION.md, committed at 3b444d7 before this
module produced any number. Nothing here may be retuned after seeing results:
the feature blocks, the runs, the gate and the decision rule are all fixed there.

Question: Tier A contains Rotterdam criterion 1 (Cycle(R/I)) and proxies for
criterion 2 (hair growth, pimples). If those blocks carry the signal, 0.896 is a
criterion-weighted triage number, not a screening number.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import RepeatedStratifiedKFold

from src.evaluation.clinical_preprocessor import TIER_A_FEATURES
from src.evaluation.honest_eval import (
    build_clinical_pipeline,
    build_soft_voting_ensemble,
    calculate_clinical_metrics,
    verify_real_data_provenance,
)

ROOT = Path(__file__).resolve().parents[2]

# --- Fixed blocks (pre-registration §2) -------------------------------------
BLOCKS: Dict[str, List[str]] = {
    "B1_cycle": ["Cycle(R/I)", "Cycle length(days)"],
    "B2_ha": ["hair growth(Y/N)", "Pimples(Y/N)", "Hair loss(Y/N)"],
    "B2_ha_strict": ["hair growth(Y/N)", "Pimples(Y/N)"],
    "B3_metabolic": ["Skin darkening (Y/N)", "Weight gain(Y/N)", "Fast food (Y/N)", "Reg.Exercise(Y/N)"],
    "Vitals": [
        "Age (yrs)",
        "BMI",
        "Pulse rate(bpm)",
        "BP _Systolic (mmHg)",
        "BP _Diastolic (mmHg)",
        "Waist:Hip Ratio",
    ],
}


def _minus(features: List[str], *blocks: str) -> List[str]:
    drop = {f for b in blocks for f in BLOCKS[b]}
    return [f for f in features if f not in drop]


A = list(TIER_A_FEATURES)

# --- Fixed runs (pre-registration §3) ---------------------------------------
CONFIGS: Dict[str, List[str]] = {
    "R0": A,
    "R1": _minus(A, "B1_cycle"),
    "R2": _minus(A, "B2_ha"),
    "R2s": _minus(A, "B2_ha_strict"),
    "R2m": _minus(A, "B2_ha", "B3_metabolic"),
    "R3": _minus(A, "B1_cycle", "B2_ha"),  # primary endpoint
    "R3s": _minus(A, "B1_cycle", "B2_ha_strict"),
    "R4": list(BLOCKS["Vitals"]),
    "B1only": BLOCKS["Vitals"] + BLOCKS["B1_cycle"],
    "B2only": BLOCKS["Vitals"] + BLOCKS["B2_ha"],
}

GATE = {"min_auc": 0.75, "min_auc_ci_lower": 0.70, "min_sens90": 0.60, "max_ece": 0.10}


def _clustered_auc_ci(
    ids: np.ndarray, y: np.ndarray, p: np.ndarray, n_boot: int = 1000, random_state: int = 42
) -> Dict[str, float]:
    """95% CI for AUC resampling PATIENTS (5 repeat appearances stay together)."""
    uniq = np.unique(ids)
    rows_by_pid = {pid: np.flatnonzero(ids == pid) for pid in uniq}
    rng = np.random.RandomState(random_state)
    draws = []
    for _ in range(n_boot):
        pick = rng.choice(uniq, size=len(uniq), replace=True)
        rows = np.concatenate([rows_by_pid[pid] for pid in pick])
        if len(np.unique(y[rows])) < 2:
            continue
        draws.append(roc_auc_score(y[rows], p[rows]))
    point = float(roc_auc_score(y, p))
    return {
        "auc": round(point, 4),
        "ci_lower": round(float(np.quantile(draws, 0.025)), 4),
        "ci_upper": round(float(np.quantile(draws, 0.975)), 4),
    }


def _run_rule0(df: pd.DataFrame) -> Dict[str, Any]:
    """Deterministic clinical rule: irregular cycle AND (hair growth OR acne). No model."""
    y = df["PCOS (Y/N)"].astype(int).to_numpy()
    pred = (
        (df["Cycle(R/I)"].to_numpy() == 4)
        & ((df["hair growth(Y/N)"].to_numpy() == 1) | (df["Pimples(Y/N)"].to_numpy() == 1))
    ).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())

    def wilson(k: int, n: int) -> List[float]:
        if n == 0:
            return [0.0, 0.0]
        z, phat = 1.96, k / n
        d = 1 + z**2 / n
        c = phat + z**2 / (2 * n)
        m = z * np.sqrt(phat * (1 - phat) / n + z**2 / (4 * n**2))
        return [round(float((c - m) / d), 4), round(float((c + m) / d), 4)]

    sens = tp / max(tp + fn, 1)
    spec = tn / max(tn + fp, 1)
    return {
        "rule": "Cycle(R/I)==4 AND (hair growth==1 OR Pimples==1)",
        "sensitivity": round(sens, 4),
        "sensitivity_ci": wilson(tp, tp + fn),
        "specificity": round(spec, 4),
        "specificity_ci": wilson(tn, tn + fp),
        "ppv_in_sample": round(tp / max(tp + fp, 1), 4),
        "npv_in_sample": round(tn / max(tn + fn, 1), 4),
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
    }


def apply_pre_registered_rule(runs: Dict[str, Any], deltas: Dict[str, Any]) -> tuple:
    """Pre-registration §5, applied verbatim: no threshold movement after seeing results."""
    r3 = runs["R3"]
    if (
        r3["passes_gate"]
        and deltas["R1"]["delta_auc"] < 0.10
        and deltas["R3"]["delta_auc"] < 0.10
        and deltas["R1"]["signal_lost_fraction"] < 0.50
    ):
        return (
            "PASS",
            "internal-validation non-criterion clinical model (report R0 and R3 together)",
        )
    return (
        "FAIL",
        "criterion-assisted pre-ultrasound triage; 0.8961 is NOT a screening number. "
        + (
            f"Criterion-free floor R3 = {r3['roc_auc']:.4f} "
            f"({r3['auc_ci_lower']:.4f}-{r3['auc_ci_upper']:.4f}) passes the gate on its own."
            if r3["passes_gate"]
            else f"Criterion-free floor R3 = {r3['roc_auc']:.4f} also fails the gate -> NOT VALIDATED as screening."
        ),
    )


def run_criterion_ablation(
    data_path: Path = ROOT / "data" / "public" / "PCOS_data.csv",
    output_json_path: Optional[Path] = ROOT / "models" / "trained" / "criterion_ablation.json",
    n_splits: int = 5,
    n_repeats: int = 5,
    random_state: int = 42,
) -> Dict[str, Any]:
    df = pd.read_csv(data_path)
    df.columns = [str(c).strip() for c in df.columns]
    verify_real_data_provenance(df)
    y = df["PCOS (Y/N)"].astype(int).to_numpy()
    ids = np.arange(len(y))

    rskf = RepeatedStratifiedKFold(n_splits=n_splits, n_repeats=n_repeats, random_state=random_state)
    folds = list(rskf.split(df, y))

    runs: Dict[str, Any] = {}
    for name, feats in CONFIGS.items():
        missing = [f for f in feats if f not in df.columns]
        if missing:
            raise KeyError(f"{name}: features absent from dataset: {missing}")
        oof = np.zeros(len(y), dtype=float)
        fold_ids: List[Any] = []
        for tr, te in folds:
            pipe = build_clinical_pipeline(feats, build_soft_voting_ensemble(random_state=random_state))
            pipe.fit(df.iloc[tr][feats], y[tr])
            oof[te] = pipe.predict_proba(df.iloc[te][feats])[:, 1]
            fold_ids.append(te)

        pooled_ids = np.concatenate([ids[te] for te in fold_ids])
        pooled_y = np.concatenate([y[te] for te in fold_ids])
        pooled_p = np.concatenate([oof[te] for te in fold_ids])
        bounds = _clustered_auc_ci(pooled_ids, pooled_y, pooled_p, random_state=random_state)
        m = calculate_clinical_metrics(pooled_y, pooled_p)
        passed = (
            bounds["auc"] >= GATE["min_auc"]
            and bounds["ci_lower"] > GATE["min_auc_ci_lower"]
            and m["sensitivity_at_90_specificity"] >= GATE["min_sens90"]
            and m["expected_calibration_error"] <= GATE["max_ece"]
        )
        runs[name] = {
            "features": feats,
            "n_features": len(feats),
            "roc_auc": bounds["auc"],
            "auc_ci_lower": bounds["ci_lower"],
            "auc_ci_upper": bounds["ci_upper"],
            "sensitivity_at_90_specificity": round(m["sensitivity_at_90_specificity"], 4),
            "balanced_accuracy": round(m["balanced_accuracy"], 4),
            "pr_auc": round(m["pr_auc"], 4),
            "ece": round(m["expected_calibration_error"], 4),
            "passes_gate": bool(passed),
        }

    rule0 = _run_rule0(df)

    base = runs["R0"]["roc_auc"]
    span = max(base - 0.50, 1e-9)
    deltas = {}
    for k in ("R1", "R2", "R2s", "R2m", "R3", "R3s", "R4"):
        d = base - runs[k]["roc_auc"]
        deltas[k] = {"delta_auc": round(d, 4), "signal_lost_fraction": round(d / span, 4)}

    verdict, wording = apply_pre_registered_rule(runs, deltas)

    out = {
        "preregistration": "docs/PREREGISTRATION_CRITERION_ABLATION.md (commit 3b444d7)",
        "dataset": "data/public/PCOS_data.csv (public Kaggle PCOS, Kerala India, N=541)",
        "protocol": f"{n_splits}x{n_repeats} RepeatedStratifiedKFold, random_state={random_state}, "
        "soft-voting ensemble, participant-clustered bootstrap 1000 draws",
        "blocks": BLOCKS,
        "gate": GATE,
        "runs": runs,
        "deltas_vs_R0": deltas,
        "rule0": rule0,
        "decision": {"verdict": verdict, "permitted_wording": wording},
        "disclaimer": "Retrospective single-cohort ablation; no external validation.",
    }

    if output_json_path is not None:
        output_json_path.parent.mkdir(parents=True, exist_ok=True)
        output_json_path.write_text(json.dumps(out, indent=2) + "\n")
    return out


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Pre-registered criterion ablation (Tier A)")
    ap.add_argument("--splits", type=int, default=5)
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--out", type=Path, default=ROOT / "models" / "trained" / "criterion_ablation.json")
    args = ap.parse_args()

    res = run_criterion_ablation(n_splits=args.splits, n_repeats=args.repeats, output_json_path=args.out)
    print(f"{'run':7} {'n':>3} {'AUC':>6} {'CI':>15} {'sens@90':>8} {'ECE':>6}  gate")
    for name, r in res["runs"].items():
        print(
            f"{name:7} {r['n_features']:3d} {r['roc_auc']:6.4f} "
            f"[{r['auc_ci_lower']:.4f},{r['auc_ci_upper']:.4f}] "
            f"{r['sensitivity_at_90_specificity']:8.4f} {r['ece']:6.4f}  "
            f"{'PASS' if r['passes_gate'] else 'FAIL'}"
        )
    print("\ndeltas vs R0:", json.dumps(res["deltas_vs_R0"], indent=None))
    print("rule0:", json.dumps(res["rule0"]["confusion"]), "sens", res["rule0"]["sensitivity"], "spec", res["rule0"]["specificity"])
    print("\nDECISION:", res["decision"]["verdict"], "|", res["decision"]["permitted_wording"])


if __name__ == "__main__":
    main()
