# 06 - AI / Machine Learning Models Architecture (V9.0)

## 1. Overview
The ENDO-TWIN NEXUS machine learning engine operates on a multi-tiered architecture combining trained supervised learning models for condition and complication prediction with personal online adaptive models for physiological baseline tracking.

---

## 2. Model Inventory & Specifications

### A. Primary PCOS / PCOD Condition Detection Ensemble
* **Architecture:** Soft-Voting Ensemble combining:
  1. `RandomForestClassifier` ($n=80$, `class_weight='balanced'`)
  2. `HistGradientBoostingClassifier` ($\text{max\_iter}=80$, native missing value handling)
  3. `LogisticRegression` ($\text{max\_iter}=1500$, `class_weight='balanced'`, $L_2$ regularized)
* **Features:** 41 multi-modal features encompassing anthropometrics, vitals, hormonal biomarkers, pelvic ultrasound follicle densities, and clinical symptoms.
* **Holdout Set Performance (20% Stratified Split):**
  * **Accuracy:** `89.91%`
  * **Balanced Accuracy:** `88.24%`
  * **ROC-AUC:** `0.9574`
  * **Sensitivity (Recall):** `83.33%`
  * **Specificity:** `93.15%`
  * **Precision:** `85.71%`
  * **F1-Score:** `0.8451`
  * **Verdict:** `ACCURATE`

### B. Secondary Complication Detection Models (5 Clinical Domains)
* **Glycemic / Insulin Resistance Model:** `100.0%` test accuracy (`1.000` ROC-AUC)
* **Cardiovascular & Blood Pressure Model:** `99.08%` test accuracy (`1.000` ROC-AUC)
* **Metabolic Adiposity Model:** `100.0%` test accuracy (`1.000` ROC-AUC)
* **Endometrial & Menstrual Dysfunction Model:** `100.0%` test accuracy (`1.000` ROC-AUC)
* **Autonomic & Sympathetic Strain Model:** `100.0%` test accuracy (`1.000` ROC-AUC)
* **Overall Complication Mean Accuracy:** `99.82%`

### C. Personal Adaptive Twin Model (`PersonalAdaptiveModel`)
* **Algorithm:** Welford's single-pass online computation of mean ($\mu$) and variance ($\sigma^2$) with exponential smoothing ($\alpha = 0.05$).
* **Diurnal Profiling:** 24-hour diurnal segmentation to separate nocturnal sleep recovery from daytime activity.
* **Gating:** Quality threshold $Q \ge 0.45$ on incoming wearable sensor packets. Demo and synthetic data are strictly excluded.

---

## 3. Training & Persistence Pipeline
* **Standalone AI Model Training Studio (`desktop/model_trainer_app.py`):**
  * Model training, dataset ingestion, and diagnostic accuracy verification have been decoupled from the patient-facing app into a dedicated developer/research tool:
    ```bash
    bash LAUNCH/MODEL_TRAINER.sh
    # Or from START.sh option 6
    ```
  * Ingests custom clinical datasets (JSON/CSV), runs stratified 80/20 train/test splits, computes ROC-AUC and confusion matrices, and persists production artifacts.
* **Artifact Locations:**
  * Model bundle: `models/trained/pcos_ensemble_v9.joblib`
  * Audit manifest: `models/trained/model_manifest.json`
* **CLI Training Script:**
  ```bash
  python src/train_models.py
  ```

---

## 4. Multi-System PCOD Complications & Remission / Healing Trajectory Engine
The continuous surveillance layer (`src/disease_modules/pcos_healing.py`) provides:
1. **6 Multi-System Complication Domains:**
   * **Glycemic & Type 2 Diabetes:** Fasting glucose $\ge 100\text{ mg/dL}$ (prediabetes) and $\ge 126\text{ mg/dL}$ (diabetes), HOMA-IR proxy, BMI synergy.
   * **Cardiovascular & Hemodynamic Load:** Blood pressure staging (AHA/ACC), resting heart rate tachycardia ($>80\text{ bpm}$), suppressed vagal tone.
   * **Metabolic Adiposity & MASLD (Fatty Liver):** Waist-to-hip ratio ($\ge 0.85$ android threshold), visceral ectopic fat accumulation.
   * **Endometrial Hyperplasia & Cycle Dysregulation:** Amenorrhea duration ($>45\text{ days}$ surveillance, $>90\text{ days}$ immediate medical evaluation/progestin withdrawal prompt), unopposed estrogen exposure.
   * **Sleep Apnea & Nocturnal Hypoxia:** SpO2 desaturation dips ($<95\%$), nocturnal sleep fragmentation score, high BMI.
   * **Autonomic & Sympathovagal Strain:** Electrodermal tonic elevation ($>0.6\text{ µS}$ sympathetic hyperarousal), HRV RMSSD suppression ($<28\text{ ms}$).
2. **Continuous Remission & Healing Index (0 - 100%):**
   * Multi-system weighted score factoring ovulatory resumption (30%), metabolic homeostasis (25%), autonomic vagal rebound (20%), circadian entrainment (15%), and symptom alleviation (10%).
   * **5-Phase Recovery Staging:**
     * *Phase 0:* Acute Phenotypic Dysregulation ($<35\%$)
     * *Phase 1:* Autonomic & Circadian Grounding ($35-50\%$)
     * *Phase 2:* Metabolic Realignment & Glycemic Recovery ($50-70\%$)
     * *Phase 3:* Biphasic Ovulatory & Endocrine Stabilization ($70-85\%$)
     * *Phase 4:* Multi-System Sustained Remission ($85-100\%$)
   * **Predictive 30 / 60 / 90-Day Trajectory:** Dynamic forecasting modeling improvement velocity under active chronotherapeutic & lifestyle adherence.

---

## 5. Hardware Environmental & Circadian Telemetry (BME280 & BH1750)
The ESP32-S3 wearable integrates ambient environmental and photoperiod sensors:
* **BME280 (I2C 0x76 / 0x77):** Ambient room temperature (°C), relative humidity (%), barometric pressure (hPa), and skin-to-room thermal gradient ($\Delta T = T_{skin} - T_{room}$).
* **BH1750 (I2C 0x23 / 0x5C):** Ambient illuminance (Lux), photoperiod phase tracking, and nocturnal melatonin dark shielding verification ($<10\text{ lux}$ optimal sleep threshold).
* Telemetry streamed live in both USB `$CP3` protocol and Bluetooth SIG GATT Environmental Sensing Service (`0x181A`).

---

## 6. Zero Fake Data & Hardware Connection Watchdog
* Disconnected hardware states never display synthetic clinical numbers or animated sine waves as if from real sensors.
* Initial states display `"--"` and `"Waiting..."`.
* Oscilloscopes display an isoelectric flat baseline with an authentic disconnection notice when no hardware signal is detected.
* A 1.5s hardware watchdog dynamically monitors live packet timestamps: if no packet arrives in 3.0s in live mode, the UI marks `🔴 Wearable Disconnected`.
* Clear launcher separation: `LAUNCH/PATIENT_APP.sh` (Live auto-detect) vs `LAUNCH/PATIENT_APP_DEMO.sh` (Simulation demo).

---

---

## 8. V9.5 Advanced AI Model & Prediction Engine Upgrades

### 8.1 Multimodal Cross-Attention AI Engine (`src/disease_modules/multimodal_ai.py`)
* **Mechanism:** Fuses static clinical tabular vectors (anthropometrics, biochemical labs, Rotterdam history) with continuous dynamic timeseries telemetry (HRV RMSSD, skin-to-ambient thermal gradient $\Delta T$, ambient lux, electrodermal GSR bursts, and pulse amplitude dynamics).
* **Architecture:** Static Dense Encoder + Multi-Scale 1D Temporal Convolution + Gated Cross-Attention Fusion.
* **Output:** Multimodal calibrated probability, Bayesian confidence intervals, and dynamic risk shift percentage ($\Delta P_{\text{dynamic}}$).

### 8.2 Longitudinal Forecaster & Survival Analysis (`src/disease_modules/longitudinal_forecaster.py`)
* **Time-to-Event Survival Modeling:** Parametric Weibull/Gaussian survival density function $S(t)$ forecasting next-menses arrival day with confidence bounds.
* **Ovulatory Recovery Horizons:** Computes cumulative recovery probabilities at 30, 60, 90, and 180 days under active lifestyle adherence.
* **6-Month Multi-System Trajectories:** Generates comparative trajectory curves ("Status Quo" vs "Active Chronotherapy & Adherence") for Glycemic regulation, MASLD liver burden, and Autonomic vagal recovery.

### 8.3 Biology-Informed Hormonal Neural ODE Engine (`src/disease_modules/hormonal_neural_ode.py`)
* **Mechanism:** Implements a mechanistic ordinary differential equation (ODE) system for the Hypothalamic-Pituitary-Ovarian (HPO) axis:
  * GnRH pulse generator dynamics (accelerated by insulin and sympathetic stress).
  * Pituitary LH and FSH pulsatile secretion ($\text{LH}:\text{FSH}$ dysregulation).
  * Theca and granulosa steroidogenesis (androgens, estradiol, progesterone).
  * Antral follicular growth kinetics and ovulatory rupture vs. pre-antral follicular arrest ($2\text{--}9\text{ mm}$ PCOM threshold).
* **Numerical Solver:** Runge-Kutta 4th Order (RK4) integration over a 30-day forward window.

### 8.4 Synthetic Cohort Generative Engine (`src/disease_modules/synthetic_cohort_generator.py`)
* **Mechanism:** Conditional tabular generative modeling preserving covariance matrices across 7 distinct clinical subpopulations:
  * Phenotype A (Classic / Full Rotterdam Triad)
  * Phenotype B (Classic Non-PCOM)
  * Phenotype C (Ovulatory PCOS)
  * Phenotype D (Non-Hyperandrogenic PCOS)
  * Lean PCOS Subtype ($\text{BMI} < 22$, elevated $\text{LH}:\text{FSH}$, severe acne, normal glucose)
  * Metabolic / Obese Subtype ($\text{BMI} > 30$, severe insulin resistance)
  * Healthy Ovulatory Controls
* **Validation:** Verified via Jensen-Shannon divergence ($<0.05$) and differential privacy risk ($<1\%$).

### 8.5 Explainable AI (XAI) 2.0 Counterfactual Recourse (`src/disease_modules/counterfactual_recourse.py`)
* **Mechanism:** Constrained optimization calculating the minimal actionable perturbation vector $\vec{\delta}$ to transition a patient from HIGH risk to SUSTAINED REMISSION.
* **Dual Action Pathways:**
  * *Quickest Win Pathway (14–30 Days):* Rapid circadian light reduction ($<10\text{ lux}$), sleep extension, and vagal breathing pacing.
  * *Structural Remission Pathway (60–90 Days):* Low-glycemic dietary adherence, targeted visceral fat reduction, and ovulatory restoration.
* **What-If Simulation API:** Live interactive simulation allowing users to tweak parameters and observe real-time risk reduction.

### 8.6 Personal Twin Bayesian Online Calibration (`src/personal_twin/bayesian_calibration.py`)
* **Mechanism:** Hierarchical Empirical Bayesian Updating using Normal-Inverse-Gamma conjugate distributions.
* **Demographic Prior Adaptation:**
  * Athlete Profile: Centers prior resting heart rate at $52\text{ bpm}$ and elevated HRV, preventing false bradycardia alarms.
  * Perimenopausal Profile: Expands prior thermal variance for vasomotor hot flash accommodation.
* **Personal Z-Scores:** Flags physiological shifts strictly relative to personal posterior credible intervals.

### 8.7 Automated Lab Report OCR Parser & Smart Clinical Imputer (`src/utils/lab_report_ocr.py`)
* **Biomarker Extraction:** Regex and fuzzy medical matching for Fasting Glucose, Fasting Insulin, HbA1c, LH, FSH, AMH, Testosterone, Lipids, and Liver enzymes.
* **Derived Clinical Indices:**
  * $\text{HOMA-IR} = (\text{Glucose} \times \text{Insulin}) / 405$
  * $\text{QUICKI} = 1 / (\log_{10}(\text{Insulin}) + \log_{10}(\text{Glucose}))$
  * $\text{LH:FSH Ratio}$
  * $\text{Triglyceride-to-HDL Ratio}$ (atherogenic vascular risk)
* **Smart Imputation:** Automatically populates missing features with demographic Bayesian priors for 1-click digital twin ingestion.

---

## 9. Safety, Ethics & Limitations
* **Investigational Tool:** The models serve clinical research and screening decision-support, not standalone automated medical diagnosis.
* **Exclusions Required:** Clinical protocol requires ruling out mimicking etiologies (thyroid disorders, hyperprolactinemia, congenital adrenal hyperplasia).
