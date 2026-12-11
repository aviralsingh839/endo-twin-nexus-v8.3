"""Pre-registered criterion ablation (docs/PREREGISTRATION_CRITERION_ABLATION.md §8).

No model fitting here: the artefact is the result. These assertions check that the
stored decision is the rule applied verbatim, and that the docs have not gone stale
against the artefact (the exact failure mode found in README V9.5 -> V12).
"""

import json
from pathlib import Path

import pytest

from src.research_dynamics.criterion_ablation import apply_pre_registered_rule

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "models" / "trained" / "criterion_ablation.json"


@pytest.fixture(scope="module")
def audit():
    assert ARTIFACT.exists(), f"missing artefact {ARTIFACT}; run src/research_dynamics/criterion_ablation.py"
    return json.loads(ARTIFACT.read_text())


def test_r0_reproduces_production_headline(audit):
    """Pipeline fidelity: the ablation harness must reproduce honest_eval's Tier A AUC."""
    assert audit["runs"]["R0"]["roc_auc"] == pytest.approx(0.8961, abs=0.005)


def test_every_ci_is_sane(audit):
    for name, r in audit["runs"].items():
        assert 0.5 <= r["roc_auc"] <= 1.0, name
        assert r["auc_ci_lower"] <= r["roc_auc"] <= r["auc_ci_upper"], name


def test_stored_decision_is_the_preregistered_rule(audit):
    verdict, wording = apply_pre_registered_rule(audit["runs"], audit["deltas_vs_R0"])
    assert verdict == audit["decision"]["verdict"]
    assert wording == audit["decision"]["permitted_wording"]


def test_r3_gate_failure_is_on_sensitivity_not_leakage(audit):
    """The demotion must be attributable: little leakage, but R3 misses the sensitivity gate."""
    r3 = audit["runs"]["R3"]
    assert audit["deltas_vs_R0"]["R3"]["delta_auc"] < 0.10, "criterion blocks unexpectedly dominant"
    assert r3["sensitivity_at_90_specificity"] < 0.60, "R3 would now pass the gate; re-run the decision"
    assert r3["roc_auc"] >= 0.75 and r3["auc_ci_lower"] > 0.70 and r3["ece"] <= 0.10


def test_r2m_and_b1only_are_the_same_feature_set(audit):
    """Dropping HA + metabolic leaves vitals + cycle; identical AUC proves determinism."""
    assert audit["runs"]["R2m"]["features"] == audit["runs"]["B1only"]["features"]
    assert audit["runs"]["R2m"]["roc_auc"] == audit["runs"]["B1only"]["roc_auc"]


def test_regulated_readme_matches_artefact(audit):
    """Guards against the doc-staleness bug: the README must quote the committed numbers."""
    readme = (ROOT / "README.md").read_text()
    r3 = audit["runs"]["R3"]
    assert f"{r3['roc_auc']:.4f}" in readme, "README does not quote the criterion-free floor"
    assert "criterion-assisted" in readme.lower() or "not a screening" in readme.lower()


def test_rule_flips_only_on_pre_registered_thresholds():
    """Synthetic: the rule must not be untouchable-by-vibes."""
    def run(name, auc, sens, ece=0.05, lo=None, gate=None):
        return {
            name: {
                "roc_auc": auc,
                "auc_ci_lower": auc - 0.03 if lo is None else lo,
                "auc_ci_upper": auc + 0.03,
                "sensitivity_at_90_specificity": sens,
                "ece": ece,
                "passes_gate": gate if gate is not None else (auc >= 0.75 and sens >= 0.60 and ece <= 0.10),
            }
        }

    runs = {**run("R0", 0.90, 0.75), **run("R1", 0.88, 0.72), **run("R3", 0.86, 0.70)}
    deltas = {"R1": {"delta_auc": 0.02, "signal_lost_fraction": 0.05},
              "R3": {"delta_auc": 0.04, "signal_lost_fraction": 0.10}}
    assert apply_pre_registered_rule(runs, deltas)[0] == "PASS"

    # same run, but R3 misses sensitivity -> pre-registered FAIL, no appeal
    runs_fail = {**runs, **run("R3", 0.86, 0.55)}
    assert apply_pre_registered_rule(runs_fail, deltas)[0] == "FAIL"

    # passes the gate, but cycle block dominates -> still FAIL
    runs_leak = {**run("R0", 0.90, 0.75), **run("R1", 0.75, 0.62), **run("R3", 0.80, 0.66)}
    deltas_leak = {"R1": {"delta_auc": 0.15, "signal_lost_fraction": 0.375},
                   "R3": {"delta_auc": 0.10, "signal_lost_fraction": 0.25}}
    assert apply_pre_registered_rule(runs_leak, deltas_leak)[0] == "FAIL"
