# Pre-Registration — Criterion-Wise Leakage Ablation (Tier A)

**Status:** COMMITTED BEFORE ANY ABLATION RESULT WAS COMPUTED.
**Commit hash of this file predates `models/trained/criterion_ablation.json`.**
If the results file exists at an earlier commit than this document, the pre-registration is void.

---

## 1. Question

Tier A contains `Cycle(R/I)` (Rotterdam criterion 1: oligo-anovulation) and
`hair growth` / `Pimples` (proxies for Rotterdam criterion 2: clinical hyperandrogenism).
Meeting 2 of 3 criteria is sufficient for a PCOS diagnosis, so Tier A may be a noisy
logical AND over the reference standard rather than a pre-diagnostic screening signal.

**Pre-registered hypothesis H1:** Tier A ROC-AUC 0.8961 is substantially criterion-driven;
removing the cycle and dermatologic blocks will drop AUC below the validation gate.

**Pre-registered null H0:** the blocks carry little unique signal; a criterion-free model
retains AUROC ≥ 0.75 and the gate, in which case the "criterion-assisted triage" framing is
unnecessarily pessimistic and the internal-validation wording may be kept.

We commit to publishing the outcome either way, including if H1 is confirmed and the
headline number must be demoted.

---

## 2. Data and pipeline (frozen)

- Dataset: `data/public/PCOS_data.csv`, N=541, 177 positive / 364 negative, prevalence 0.3272.
  Public Kaggle PCOS cohort (Kerala, India). No new data, no relabelling, no resampling.
- Folds: `RepeatedStratifiedKFold(n_splits=5, n_repeats=5, random_state=42)` — identical to
  `src/evaluation/honest_eval.py`. All preprocessing (sanity clipping, winsorization at
  training-fold quantiles, scaling), feature engineering, and calibration are fitted inside
  the training fold only.
- Model: `build_soft_voting_ensemble(random_state=42)` wrapped in `build_clinical_pipeline`,
  the same estimator that produced the 0.8961 headline. No retuning per configuration.
- Primary metric: ROC-AUC. Secondary: sensitivity at 90% specificity, ECE (10 bins).
- Uncertainty: participant-clustered bootstrap, 1000 draws over the 541 patient IDs
  (each patient appears in 5 test folds; resampling rows would understate the CI ~√5).
- Software: scikit-learn, seeds fixed, single machine, CPU only.

### Feature blocks (fixed before running)

| Block | Features | Rationale |
|---|---|---|
| `B1_cycle` | `Cycle(R/I)`, `Cycle length(days)` | Rotterdam criterion 1 |
| `B2_ha` | `hair growth(Y/N)`, `Pimples(Y/N)`, `Hair loss(Y/N)` | Rotterdam criterion 2 proxies |
| `B2_ha_strict` | `hair growth(Y/N)`, `Pimples(Y/N)` | Core HA proxies only; `Hair loss` is non-specific (thyroid/iron) |
| `B3_metabolic` | `Skin darkening (Y/N)`, `Weight gain(Y/N)`, `Fast food (Y/N)`, `Reg.Exercise(Y/N)` | Acanthosis nigricans + lifestyle; **not** a Rotterdam criterion |
| `Vitals` | `Age (yrs)`, `BMI`, `Pulse rate(bpm)`, `BP _Systolic (mmHg)`, `BP _Diastolic (mmHg)`, `Waist:Hip Ratio` | Anthropometric floor |

### Correction to the external audit's spec (recorded before running)

The audit defined `B1` as "`Cycle(R/I)` + `Cycle length(days)`" on the assumption that
`Cycle length(days)` is the cycle interval (21–45 days). **It is not.** In this file it is
bleeding duration: min 0, median 5, max 12, and `clinical_preprocessor.py` already caps it at
0–14. Therefore:

- `B1_cycle`'s Rotterdam signal is carried by `Cycle(R/I)` almost alone; the predicted effect
  of dropping `B1` is a **lower bound** on the cycle block's true importance.
- `Skin darkening` is moved **out** of the hyperandrogenism block and into `B3_metabolic`
  (acanthosis nigricans is an insulin-resistance sign, not an androgen sign).
- `Hair loss` is reported in both `B2_ha` and `B3`, because it is non-specific.

---

## 3. Runs (fixed; no additions after seeing results)

| ID | Configuration | Type |
|---|---|---|
| `R0` | all 15 Tier A features | baseline (must reproduce 0.8961 ± 0.005) |
| `R1` | `R0 − B1_cycle` | leave-one-block-out |
| `R2` | `R0 − B2_ha` | leave-one-block-out |
| `R2s` | `R0 − B2_ha_strict` | sensitivity (excludes `Hair loss`) |
| `R2m` | `R0 − B2_ha − B3_metabolic` | sensitivity (all dermatologic + lifestyle out) |
| `R3` | `R0 − B1_cycle − B2_ha` | **PRIMARY ENDPOINT** |
| `R3s` | `R0 − B1_cycle − B2_ha_strict` | sensitivity primary |
| `R4` | `Vitals` only | floor |
| `B1only` | `Vitals + B1_cycle` | add-one-block |
| `B2only` | `Vitals + B2_ha` | add-one-block |
| `Rule0` | deterministic `Cycle(R/I)==4 AND (hair growth OR Pimples)` | no model |

`Rule0` is reported as sensitivity/specificity/PPV/NPV with Wilson intervals, not AUC.

---

## 4. Validation gate (unchanged, pre-existing)

A configuration passes only if **all four** hold, evaluated on the participant-clustered
bootstrap point estimates / CI lower bound:

1. `roc_auc >= 0.75`
2. `roc_auc_ci_lower > 0.70`
3. `sensitivity_at_90_spec >= 0.60`
4. `ece <= 0.10`

---

## 5. Decision rule (fixed before running)

Definitions: `ΔAUC_b = AUC(R0) − AUC(b)` for block `b`;
`L_b = ΔAUC_b / (AUC(R0) − 0.50)` = Signal-Lost Fraction.

**PASS (screening wording retained)** — only if **all** of:
- `R3` passes all four gate criteria, **and**
- `ΔAUC_B1 < 0.10`, **and**
- `ΔAUC_B1+B2 < 0.10`, **and**
- `L_B1 < 0.50`.

Permitted wording: "internal-validation non-criterion clinical model", reporting `R3` and
`R0` together, still not population screening.

**FAIL (screening wording abandoned)** — if any of the above fails:
- the `0.8961` number is permanently demoted to **"criterion-assisted pre-ultrasound triage"**;
- the headline screening number becomes `AUC(R3)` labelled **`NOT VALIDATED` as screening**
  unless `R3` independently passes the gate, in which case it becomes
  "criterion-free floor (internal validation)";
- `README.md` §5, `docs/MODEL.md` §2, and the exhibition tier table are rewritten accordingly.

**No post-hoc threshold movement.** If the result sits within 0.01 of a decision boundary, it
is reported as "boundary case, rule applied as written", not re-run.

---

## 6. Dominance diagnostics (interpretation, fixed in advance)

- **B1 dominance** (`ΔAUC_B1 ≥ 0.10` or `L_B1 ≥ 0.50`): the model is principally detecting
  irregular bleeding — it will systematically miss ovulatory PCOS phenotypes (lean, phenotype C)
  and will false-alarm on thyroid disease, hyperprolactinaemia, OCP use and stress at 10%
  prevalence where irregular cycles are common. This is the more damaging outcome of the two,
  because it means the model's errors are biased by a competing-diagnosis base rate, not
  random.
- **B2 dominance** (`ΔAUC_B2 ≥ 0.10` or `L_B2 ≥ 0.50`): the model is reading clinician-coded
  dermatologic checkboxes — a retrospective coding artefact that will not transport to a
  prospective clinic where the same boxes are ticked differently.

Both outcomes demote the screening claim; `B1` additionally invalidates the phenotype-coverage
argument in the exhibition narrative.

---

## 7. Self-falsification of *this* pre-registration

This document's pessimism is wrong if **all** of: `AUC(R3) ≥ 0.78`, `R3` CI-lower `> 0.72`,
`R3` sens@90 `≥ 0.60`, `ECE ≤ 0.10`, `ΔAUC_B1+B2 < 0.08`. In that case the criterion-overlap
diagnosis is overstated; before restoring any screening wording, feature importances must be
checked for a site/coding proxy hidden in `Weight gain`, `Fast food`, or `Skin darkening`.

---

## 8. Machine-checkable assertions (run in `tests/test_criterion_ablation.py`)

```
assert R0.auc == pytest.approx(0.8961, abs=0.005)          # pipeline fidelity
assert all(auc in [0.5, 1.0] for every run)                 # sanity
assert criterion_ablation.verdict in {"PASS", "FAIL"}
assert decision == pre_registered_rule(R0, R3, deltas)      # rule, not vibes
assert coverage of every bootstrap CI: ci_lower <= auc <= ci_upper
```
