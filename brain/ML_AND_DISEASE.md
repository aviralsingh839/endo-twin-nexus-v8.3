# ML Models, Disease Branches & Clinical Evaluation

> Consult this file for any task involving disease engines, AI inference, training, XAI, conformal uncertainty, or model artifacts.

---

## 0. Headline numbers (source of truth: `models/trained/honest_eval.json`)

Public Kaggle PCOS cohort, Kerala India, N=541 (177+/364-), 5x5 nested CV, 25 folds.
| Tier | Features | ROC-AUC (95% CI) | Bal. acc | Sens@90%spec | ECE |
|---|---|---|---|---|---|
| A | 15, no labs | 0.8961 (0.8641-0.9231) | 0.826 | 0.757 | 0.044 |
| B | 22, + serum panel | 0.8957 (0.8628-0.9234) | 0.815 | 0.740 | 0.045 |
| C | 25, + ultrasound | 0.9600 (0.9422-0.9746) | 0.893 | 0.876 | 0.040 |

- **Tier B is a null result**: equal to Tier A. Labs without imaging add no discrimination here.
- **Tier A is NOT a screening claim** (pre-registered criterion ablation, `docs/PREREGISTRATION_CRITERION_ABLATION.md` @ `3b444d7`, artefact `models/trained/criterion_ablation.json`): removing the cycle block costs 0.0223 AUC, the HA block 0.0306, both 0.0601 (L=0.15) — so leakage is small — but the criterion-free `R3` is 0.8348 (0.7966–0.8702) with sens@90%spec 0.548 and **fails the gate**. Verdict `FAIL`; Tier A = *criterion-assisted pre-ultrasound triage*. Quote 0.735 sens @ 90% spec, never "0.896 screening".
- **Accuracy is saturated on this cohort**: seed averaging (−0.0009, CI −0.0024..+0.0007) and engineered vitals features (−0.0016, CI −0.0052..+0.0017) both straddle zero. A higher number here would be leakage.
- **Tier C has incorporation bias**: follicle counts are a Rotterdam criterion, so 0.96 is not a screening claim. Tier A is the screening claim.
- Never call N=541 "private clinic data" — it is the public Kaggle/Kerala cohort.
- C-VoI triage: `src/research_dynamics/conformal_voi_triage.py` → `models/trained/conformal_voi_triage.json`, which also carries `exact_replay_pareto_audit` (participant-clustered bootstrap LCB + policy selection) and `patient_records` (re-auditable without refitting).
- **C-VoI exact-replay verdict (negative for its own headline):** the cheapest gate-passing policy is `tier_a_only` at ₹0. `conformal_voi_stepwise_triage` costs ₹1,233.6/pt and sits on the Pareto frontier only for **+3.1 pp coverage** (0.937 vs 0.906) while abstaining **more** (18.9% vs 17.6%). "−71.3% cost" is against full workup (₹4,300), **not** against the free policy — never quote it alone.

---

## 1. Five Multi-Disease Branches (`src/disease_branches/`)

Each disease branch is isolated, has its own clinical engine, trained `.joblib` model, and self-learning twin support.

| File | Lines | Key Classes / Functions | Domain |
| :--- | :---: | :--- | :--- |
| `src/disease_branches/branch_definitions.py` | 259 | `DiseaseBranchType`, `DiseaseBranchMeta`, `get_branch_meta` | Enum & metadata for all 5 branches |
| `src/disease_branches/pcos_engine.py` | 430 | `PCOSAssessmentResult`, `PCOSEngine` | PCOS & Reproductive-Endocrine (V12.0 honest Tier-Routed ML + Rotterdam, zero fake defaults) |
| `src/disease_branches/endometriosis_engine.py` | 936 | `EndometriosisAssessmentResult`, `EndometriosisEngine` | Endometriosis & Adenomyosis Guideline Reference Calculator |
| `src/disease_branches/diabetes_engine.py` | 405 | `DiabetesAssessmentResult`, `DiabetesEngine` | Type 2 Diabetes & Cardiometabolic Guideline Reference Calculator |
| `src/disease_branches/autonomic_pots_engine.py` | 378 | `POTSAssessmentResult`, `AutonomicPOTSEngine` | POTS & Autonomic Dysregulation Guideline Reference Calculator |
| `src/disease_branches/thyroid_engine.py` | 371 | `ThyroidAssessmentResult`, `ThyroidEngine` | Thyroid & Basal Metabolism Guideline Reference Calculator |
| `src/disease_branches/branch_self_learning_twin.py` | 278 | `BranchTwinState`, `BranchSelfLearningTwin` | Per-branch self-learning digital twin |
| `src/disease_branches/isolated_branch_store.py` | 359 | `IsolatedBranchStore` | Isolated per-patient, per-branch SQLite/JSON storage |
| `src/disease_branches/train_branch_models.py` | 664 | `load_real_*_cohort`, `train_*_models` | Real-data training suite for all 5 branches |

---

## 2. Disease Modules & Advanced AI Engines (`src/disease_modules/`)

| File | Lines | Key Classes / Functions | Purpose |
| :--- | :---: | :--- | :--- |
| `src/disease_modules/base.py` | 94 | `DiseaseModule` | Base API for V8.3 disease modules |
| `src/disease_modules/registry.py` | 98 | `ModuleInfo`, `DiseaseModuleRegistry` | Registry for disease modules |
| `src/disease_modules/pcos.py` | 410 | `PCOSModule` | Core PCOS research module |
| `src/disease_modules/pcos_ai_inference.py` | 630 | `PCOSAIPredictor`, `extract_cycle_interval_days`, `extract_bleeding_duration_days`, `run_benchmark_cases` | V12.0 Tier-Routed (A/B/C) Calibrated + Split-Conformal LAC inference & 10% Bayes prevalence calibration |
| `src/disease_modules/pcos_complications.py` | 260 | `PCOSComplicationContextEngine` | Honest ADA 2024 / ACC-AHA / ACOG >=90d / STOP-BANG complication context (`CLINICAL_DATA_NEEDED` on missing labs) |
| `src/disease_modules/pcos_healing.py` | 590 | `ComplicationDomain`, `HealingTrajectoryResult`, `PCODComplicationsAndHealingEngine`, `compute_stop_bang_score` | V12.0 Honest longitudinal OLS + Mann-Kendall remission tracker & guideline complication domains (zero fake slopes/defaults) |
| `src/disease_modules/nhanes_metabolic_screener.py` | 265 | `load_real_nhanes_reproductive_female_cohort`, `train_and_evaluate_nhanes_screeners` | Real CDC NHANES 2017–2018 female (18–45) calibrated 5x5 CV screener for `HOMA-IR>=2.5` & `HbA1c>=5.7%` (zero synthetic) |
| `src/disease_modules/pmos_predictor.py` | 452 | `PMOSPredictionResult`, `predict_pmos`, `predict_pmos_from_profile` | PMOS clinical & physiological predictor |
| `src/disease_modules/autonomic.py` | 249 | `AutonomicModule` | Autonomic / stress regulation module |
| `src/disease_modules/cardiometabolic.py` | 237 | `CardiometabolicModule` | Cardiometabolic risk module |
| `src/disease_modules/sleep.py` | 273 | `SleepModule` | Sleep / circadian health module |
| `src/disease_modules/ultrasound_cv_ai.py` | 442 | `DetectedFollicle`, `UltrasoundAnalysisResult`, `ClassicalMorphologicalUltrasoundPrototype` | Classical Morphological Ultrasound Prototype (Unvalidated) |
| `src/disease_modules/xai_explainer.py` | 365 | `FeatureContribution`, `XAIExplanationResult`, `XAIExplainer` | SHAP feature attribution & explainability (aligned with fixed `Cycle(R/I)` 4=Irregular, 2=Regular) |
| `src/disease_modules/counterfactual_recourse.py` | 381 | `RecourseAction`, `CounterfactualRecourseResult`, `CounterfactualRecourseEngine` | XAI 2.0 DiCE counterfactual recourse |
| `src/disease_modules/hormonal_neural_ode.py` | 290 | `HormonalSimulationResult`, `MechanisticHPOAxisODESimulator` (alias `HormonalNeuralODE`) | Continuous 7-state Educational Mechanistic HPO-Axis ODE Simulator (RK4, zero `is_healthy` branch) |
| `src/disease_modules/longitudinal_forecaster.py` | 231 | `NextMensesForecast`, `LongitudinalHorizonResult`, `LongitudinalForecaster` | Survival analysis & menses forecasting |
| `src/disease_modules/cycle_forecaster.py` | 290 | `CyclePhasePrediction`, `CycleForecaster` | Ovulation & menstrual cycle phase forecasting |
| `src/disease_modules/multimodal_ai.py` | 364 | `MultimodalInferenceResult`, `WeightedClinicalTelemetryFusionEngine` (alias `MultimodalAIEngine`) | Weighted Clinical + Telemetry Risk Fusion Engine |

---

## 3. Training, Evaluation, Fusion & Rules

| File | Lines | Key Classes / Functions | Purpose |
| :--- | :---: | :--- | :--- |
| `src/evaluation/clinical_preprocessor.py` | 365 | `ClinicalPCOSPreprocessor`, `TIER_A_FEATURES`, `TIER_B_LABS`, `TIER_C_ULTRASOUND`, `bayes_prior_odds_adjust`, `deduplicate_pcos_patients`, `drop_noisy_pcos_columns` | Fold-isolated winsorization (`[0.5%, 99%]`), endocrine feature engineering, Bayes shift & mirror deduplication |
| `src/train_models.py` | 455 | `build_augmented_training_dataset`, `train_tier_routed_production_models`, `main` | Deduplicated Tier A/B/C calibrated + Split-Conformal LAC production training & export |
| `src/train_multi_disease.py` | 471 | `load_real_pcos_data`, `train_and_evaluate_multi_disease` | Multi-disease clinical screening training |
| `src/predict_pcos.py` | 15 | CLI wrapper | Quick CLI for `pcos_ai_inference.py` |
| `src/evaluation/honest_eval.py` | 1295 | `verify_real_data_provenance`, `build_clinical_pipeline`, `run_subgroup_fairness_audit`, `compute_expected_calibration_error`, `calculate_clinical_metrics`, `compute_bootstrap_confidence_intervals`, `evaluate_gate_verdict` | **V12.0 Leakage-Free 5x5 Nested CV, Split-Conformal LAC & South Asian BMI/Age/Cycle Subgroup Fairness Audit** |
| `src/endo_twin/uncertainty/general_uncertainty.py` | 342 | `ConformalPredictionResult`, `ConformalClinicalClassifier`, `GeneralUncertaintyModel` | Fail-closed Split-Conformal LAC predictor supporting DataFrame pipelines |
| `src/fusion/multimodal_fusion.py` | 359 | `FusionFeature`, `FusionContext`, `FusionResult`, `FusionEngine` | Multimodal physiological + clinical fusion |
| `src/explainability/explanation_engine.py` | 167 | `ExplanationEngine` | Human-readable clinical explanation builder |
| `src/core/clinical_rules.py` | 564 | `ClinicalRuleResult`, `ClinicalRuleEngine`, `ClinicalRulePredictor` | Clinical guideline rule engine for secondary conditions |
| `src/synthetic_for_testing/synthetic_cohort_generator.py` | 269 | `SyntheticCohortMetrics`, `SyntheticCohortGenerator` | Synthetic cohort generator (testing only — never mix into real eval!) |
| `src/utils/online_data_fetcher.py` | 995 | `OnlineDataFetcher` | Deduplicated real clinical dataset ingestion (Kerala 541, NHANES, UCI, PhysioNet) |

---

## 3B. V11–V12 Research Dynamics (`src/research_dynamics/` — 5 Modules)

| File | Key Classes / Functions | Purpose |
| :--- | :--- | :--- |
| `src/research_dynamics/conformal_voi_triage.py` | `run_conformal_voi_triage_benchmark`, `format_triage_comparison_table`, `DEFAULT_INDIAN_TEST_COSTS_INR` | **V12.0 Cost-Aware Conformal Value-of-Information (C-VoI) Stepwise PCOS Triage** across 5x5 CV (INR ₹ savings vs >=90% coverage) |
| `src/research_dynamics/signal_dynamics.py` | `measured_features`, `fit_recovery`, `lagged_correlation`, `spectral_coherence`, `wavelet_relationship` | ENDO-ECHO recovery & wild-block bootstrap, ENDO-SYNC lag/coherence/Morlet wavelet/PLV/EDI |
| `src/research_dynamics/modeling_validation.py` | `rolling_resilience`, `forecast_local_level`, `conformal_threshold`, `conformal_set`, `nested_grouped` | ENDO-FORECAST (Kalman/BOCPD/Ridge VAR), Longitudinal DES, ENDO-QUERY VoI, grouped CV |
| `src/research_dynamics/storage_and_auth.py` | `ResearchStore` (schema v2), `LocalAuth`, `import_observations`, `validate_and_deduplicate` | Consent-scoped SQLite session/lab/DES store, PBKDF2 local operator auth, lab CSV validator |
| `src/research_dynamics/workbench.py` | `METRICS`, `analyze` | Unified research-only analysis dispatcher |

---

## 4. Disease Model Plugin Adapter (`disease_models/chrono_pcos/`)

- `disease_models/chrono_pcos/manifest.py`, `model/chrono_pcos_model.py`, `model/real_pcos_model_adapter.py`, `features/pcos_features.py`, `chrono_metabolic/pcos_chrono_metabolic.py`, `ultrasound/pcos_ultrasound.py`, `reports/pcos_reports.py`

---

## 5. Saved Model Artifacts (`models/`)

- **Disease Branches (`models/disease_branches/`)**: `pcos_rotterdam_ai.joblib`, `endometriosis_ai.joblib`, `diabetes_ai.joblib`, `pots_ai.joblib`, `thyroid_ai.joblib`, `models_manifest.json`
- **Trained V12.0 Tier-Routed & Research Artifacts (`models/trained/`)**:
  - `pcos_tier_a.joblib`, `pcos_tier_b.joblib`, `pcos_tier_c.joblib` (individual Split-Conformal LAC tier models)
  - `pcos_ensemble_v9.joblib` (unified V12.0 Tier-Routed conformal bundle) & `model_manifest.json`
  - `honest_eval.json` (5x5 nested CV + Split-Conformal + South Asian subgroup fairness audit)
  - `conformal_voi_triage.json` (5x5 CV Cost-Aware C-VoI stepwise triage benchmark)
  - `nhanes_metabolic_screener.joblib` & `nhanes_metabolic_screener.json` (real CDC NHANES HOMA-IR / HbA1c screeners)
  - `calibration_tier_a.png`, `calibration_tier_b.png`, `calibration_tier_c.png`
