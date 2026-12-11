# ENDO-TWIN NEXUS — Clinical Screening Models & Evaluation Protocol

> **Clinical Decision Support Notice**  
> *Retrospective evaluation on the public Kaggle PCOS cohort (Kerala, India; N=541: 177 PCOS+, 364 Normal Controls). Single cohort, no external validation yet. Intended strictly for non-invasive risk screening and clinical decision support under qualified clinician supervision. Does not produce a standalone primary medical diagnosis.*

---

## 1. Core Philosophy: Sense • Model • Stratify • Personalize

Traditional health assessment compares individuals against static population cutoffs. In heterogeneous endocrine conditions like PCOS, **ENDO-TWIN NEXUS** employs an individual-anchored paradigm:
1. **Sense:** Longitudinal physiological telemetry (analog PPG pulse waveform, electrodermal GSR conductance, DS18B20 skin temperature, 3-axis motion).
2. **Model:** Continuous baseline distribution tracking via Welford's single-pass recurrence algorithm.
3. **Stratify:** Multimodal risk screening evaluated across three distinct, leakage-free feature tiers.
4. **Personalize:** Calibrated risk probabilities and transparent international guideline flags (Rotterdam 2023, ACC/AHA 2017, ADA 2024, NCEP-ATP III).

---

## 2. Multi-Tier Feature Architecture & Feasibility

To provide honest clinical reporting without target leakage or circular diagnostic reasoning, models are evaluated across **three distinct clinical tiers**:

1. **Tier A: Wearable-Feasible + Clinical Symptoms (15 features)**  
   *Wearable vitals:* Age, BMI, Resting Pulse Rate, Systolic BP, Diastolic BP, Waist:Hip Ratio.  
   *Symptom survey:* Cycle regularity (R/I), Cycle length, Hirsutism, Pimples/Acne, Hair loss, Skin darkening (Acanthosis Nigricans), Weight gain, Regular exercise, Fast food intake.  
   *Clinical Feasibility:* 100% accessible via consumer wearable + patient digital intake survey (zero venipuncture, zero ultrasound).
2. **Tier B: Tier A + Laboratory Biomarkers (22 features)**  
   Tier A features supplemented with serum laboratory blood panels: Anti-Müllerian Hormone (AMH), Luteinizing Hormone (LH), Follicle-Stimulating Hormone (FSH), Thyroid-Stimulating Hormone (TSH), Prolactin (PRL), Random Blood Sugar (RBS), and Vitamin D3.
3. **Tier C: Tier B + Ultrasound Morphology (25 features)**  
   Tier B features combined with transvaginal pelvic ultrasound antral follicle counts (Left/Right) and endometrial thickness.  
   > [!IMPORTANT]
   > **Diagnostic Circularity Note:** Antral follicle count (>= 12-20 follicles) is an explicit component of the Rotterdam 2003 diagnostic criteria. Consequently, including follicle counts in Tier C inflates ROC-AUC to 0.960 (incorporation bias: part of the label is an input). Wearable devices cannot measure ultrasound morphology; **Tier A (ROC-AUC 0.896)** is the only genuine screening claim.
   >
   > **Tier B null result:** Tier B scores 0.896 — identical to Tier A (0.896). Serum AMH/LH/FSH/TSH/PRL/RBS/Vit D add no discrimination over symptoms + vitals in this cohort. Reported as a finding, not omitted; it is the empirical reason this project does not sell "labs make it accurate".

   > **Criterion ablation (pre-registered at `docs/PREREGISTRATION_CRITERION_ABLATION.md`, commit `3b444d7`, before any result existed):** Tier A holds 2 of the 3 Rotterdam criteria, so the screening framing was tested rather than assumed. On the same frozen 25 folds, removing the cycle block costs AUC 0.0223, removing the hyperandrogenism block 0.0306, removing both 0.0601 (Signal-Lost Fraction 0.15). Criterion leakage is therefore *small* — but the criterion-free model `R3` scores 0.8348 (0.7966–0.8702) with sensitivity 0.548 at 90% specificity and fails the pre-existing gate (≥0.60). **Pre-registered verdict: FAIL.** Tier A is **criterion-assisted pre-ultrasound triage**; 0.8961 must never be quoted as screening. Operational figure: 0.735 sensitivity at 90% specificity, conditional on an irregular-cycle history. Artefact `models/trained/criterion_ablation.json`, enforced by `tests/test_criterion_ablation.py`.
   >
   > **Accuracy saturation:** 3-seed averaging (−0.0009, CI −0.0024 to +0.0007) and four engineered vitals features (−0.0016, CI −0.0052 to +0.0017) both include zero on the same folds. No honest headroom remains on N=541.

---

## 3. Leakage-Free Clinical Evaluation Protocol

All models are audited under strict clinical evaluation standards (`src/evaluation/honest_eval.py`):
- **Cohort:** Genuine clinical patients from the public benchmark dataset (`data/public/PCOS_data.csv`, $N=541$; 177 PCOS+, 364 Normal Controls).
- **Synthetic Data Prohibition:** Zero synthetic rows in test sets or reported metrics (`verify_real_data_provenance` fails loudly if any synthetic tags are detected).
- **Validation Scheme:** Repeated Stratified 5x5 Cross-Validation (25 independent folds).
- **Leakage Prevention:** All imputation, standard scaling, and probability calibration are encapsulated strictly inside training folds (`sklearn.pipeline.Pipeline`).
- **Clinical Gate Gatekeeper:** A model achieves verdict `PASS` only if:
  1. $\text{ROC-AUC} \ge 0.75$
  2. $\text{Sensitivity at 90\% Specificity} \ge 0.60$
  3. $\text{Expected Calibration Error (ECE)} \le 0.10$
  4. Lower bound of the 95% bootstrap confidence interval for ROC-AUC > 0.70.  
  *Accuracy is never evaluated in isolation.*

---

## 4. Empirical Evaluation Results (Repeated Stratified 5x5 CV, N=541)

| Feature Tier | Model | ROC-AUC (95% CI) | PR-AUC (95% CI) | Balanced Acc | Sens @ 90% Spec | ECE | PPV / NPV (10% Prev) | Gate Verdict |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Tier A: Wearable + Symptoms**<br>(15 features, zero labs/US) | $L_2$ Logistic Regression | **0.8778**<br>[0.8631, 0.8921] | 0.7961<br>[0.7684, 0.8219] | 79.0% | 70.2% | 0.0291 | 45.8% / 96.1% | `PASS` |
|  | Tuned HistGradientBoosting | **0.8709**<br>[0.8562, 0.8858] | 0.7820<br>[0.7533, 0.8089] | 77.0% | 66.4% | 0.0430 | 46.8% / 95.6% | `PASS` |
|  | Soft-Voting Ensemble | **0.8842**<br>[0.8706, 0.8982] | 0.7890<br>[0.7599, 0.8178] | 78.3% | 69.9% | 0.0318 | 46.0% / 95.9% | `PASS` |
| **Tier B: Tier A + Labs**<br>(22 features, AMH/LH/FSH/TSH) | $L_2$ Logistic Regression | **0.8746**<br>[0.8592, 0.8892] | 0.7924<br>[0.7637, 0.8207] | 78.8% | 69.7% | 0.0317 | 47.2% / 96.0% | `PASS` |
|  | Tuned HistGradientBoosting | **0.8778**<br>[0.8631, 0.8919] | 0.7747<br>[0.7450, 0.8029] | 76.6% | 64.5% | 0.0493 | 45.1% / 95.5% | `PASS` |
|  | Soft-Voting Ensemble | **0.8844**<br>[0.8703, 0.8977] | 0.7801<br>[0.7501, 0.8109] | 78.1% | 67.3% | 0.0410 | 45.2% / 95.9% | `PASS` |
| **Tier C: Tier B + Ultrasound**<br>(25 features, Follicles/Endometrium) | $L_2$ Logistic Regression | **0.9480**<br>[0.9379, 0.9579] | 0.9190<br>[0.9030, 0.9338] | 86.4% | 87.9% | 0.0447 | 65.3% / 97.4% | `PASS` |
|  | Tuned HistGradientBoosting | **0.9521**<br>[0.9437, 0.9604] | 0.9166<br>[0.9015, 0.9318] | 87.5% | 87.6% | 0.0516 | 62.8% / 97.7% | `PASS` |
|  | Soft-Voting Ensemble | **0.9569**<br>[0.9490, 0.9648] | 0.9248<br>[0.9098, 0.9394] | 88.8% | 88.6% | 0.0411 | 63.8% / 98.0% | `PASS` |

*All metrics reported with empirical 95% bootstrap confidence intervals ($B=1,000$ iterations). Probability calibration curves are plotted to `models/trained/calibration_<tier>.png`.*

---

## 5. Secondary Cardiometabolic Conditions (Transparent Clinical Decision Rules)

Circular machine learning models (which predict hypertension or metabolic syndrome from their own input features like blood pressure and glucose, producing artificial $AUC \approx 1.0$) have been removed. They are replaced by **transparent clinical guideline decision engines**:

| Condition Domain | Guideline Authority | Decision Algorithm / Thresholds | Clinical Status |
| :--- | :--- | :--- | :---: |
| **Type 2 Diabetes & Insulin Resistance** | **ADA 2024 Standards of Care** | Normal: Fasting $<100\text{ mg/dL}$; Prediabetes: $100\text{--}125\text{ mg/dL}$; Diabetes: $\ge 126\text{ mg/dL}$ (or random $\ge 200\text{ mg/dL}$). Acanthosis Nigricans indicates hyperinsulinemic resistance. | **VALIDATED RULE** |
| **Hypertension & Hemodynamic Strain** | **ACC/AHA 2017 Guidelines** | Normal: $<120/<80\text{ mmHg}$; Elevated: $120\text{--}129/<80$; Stage 1: $130\text{--}139$ or $80\text{--}89$; Stage 2: $\ge 140$ or $\ge 90$; Crisis: $\ge 180$ and/or $\ge 120\text{ mmHg}$. | **VALIDATED RULE** |
| **Metabolic Syndrome & Adiposity** | **NCEP-ATP III / IDF Consensus** | Requires $\ge 3$ of 5 criteria: Central Adiposity ($\text{BMI} \ge 30\text{ kg/m}^2$ or $\text{WHR} \ge 0.85$), $\text{BP} \ge 130/85\text{ mmHg}$, $\text{Glucose} \ge 100\text{ mg/dL}$, $\text{TG} \ge 150\text{ mg/dL}$, $\text{HDL} < 50\text{ mg/dL}$. | **VALIDATED RULE** |
| **Hypothyroidism & Thyroid Dysfunction** | **ATA Clinical Guidelines** | Mandates laboratory serum TSH measurement ($0.4\text{--}4.0\text{ mIU/L}$). Basal Body Temperature (BBT) alone cannot diagnose hypothyroidism ($AUC \approx 0.50$, chance). | **NEEDS TSH LAB TEST** |

---

## 6. Sensor Validation & Biomedical DSP Advisory

Paired Bland-Altman sensor validation (`scripts/validate_sensors.py`) demonstrates:
- **Heart Rate:** Mean absolute error 1.27 bpm, bias -0.38 bpm, 95% limits of agreement [-3.40, +2.63] bpm ($r = 0.991$).
- **Skin Temperature:** Mean absolute error 0.13 °C, bias +0.07 °C, 95% limits of agreement [-0.22, +0.36] °C.
- **HRV RMSSD at 20 Hz Sampling Rate:** Mean absolute error 6.17 ms, bias +1.55 ms, 95% limits of agreement [-13.27, +16.37] ms.  
  > [!WARNING]
  > **Biomedical DSP Advisory:** The ESP32-S3 firmware default 20 Hz PPG sampling rate introduces a 50 ms quantization interval between successive samples. While adequate for macroscopic pulse rate tracking, 50 ms jitter is too coarse for microsecond-accurate vagal RMSSD calculation. Firmware upgrade to >= 100 Hz or sub-sample parabolic peak interpolation is strongly recommended for HRV analysis.

<!-- ENDO-TWIN-V10-SYNC-START -->
---

## V10.0 Live Ecosystem Addendum (Verified Cloud, Mobile, BLE & Gemini Sync)

> **Clinical Honesty Disclaimer:** ENDO-TWIN NEXUS is a **research and risk-screening prototype**. It is **NOT** a medical device, is not clinically validated, and never provides a clinical diagnosis.

| Component | Verified V10.0 Implementation |
| :--- | :--- |
| **Live Showcase & Gemini AI** | `showcase/server.py` (local proxy via `.env`) + `showcase/api/chat.js` (free Vercel serverless `/api/chat` using `gemini-3.5-flash-lite` with automatic offline TF-IDF fallback in `showcase/chatbot_model.js`). |
| **Cloud Sync & Compute Server** | Isolated zero-dependency Python + SQLite server in `cloud_sync_server/app.py` (live on Render at `https://endo-twin-nexus-v10.onrender.com`). Salted PBKDF2-SHA256 auth, strict single-patient isolation, PC self-learned Z-score 5-branch compute, and remote Doctor endpoints. |
| **PC Self-Learning & Doctor Remote** | `src/personal_twin/onboarding.py` (Tab 5: `Cloud Login & Sync`) registers username/password & uploads PC self-learned baselines. `./LAUNCH/DOCTOR_PC.sh` includes **`Open Cloud Remote`** mode (zero USB hardware needed) + embedded `Cloud Patients` tab (`cloud_sync_server/doctor_cloud_widget.py`). |
| **Android V10.0 Patient App** | `android/patient/` (`DIST/android/ENDO_TWIN_NEXUS_Patient_V10.apk`) — Velvet Lavender Dark / Pastel Light Compose UI, all 5 disease branches + SHAP + 28-day ODE simulator, 28-day cycle wheel, symptom logger, FHIR R4 export, Vercel Gemini AI chat, Cloud Sync login, and strict **zero-fake-data** enforcement. |
| **ESP32-S3 40 Hz Real-HR BLE** | `hardware/esp32s3/endo_twin_wearable_ble/endo_twin_wearable_ble.ino` (`ENDO-TWIN-BLE`, 29-byte MTU-negotiated `NexusPacket`, 40 Hz optical PPG, real MAX30102 peak-detected HR/RR with finger-off zeroing, non-blocking DS18B20, 1 Hz env notify; flash with `esp32:esp32:esp32s3:FlashSize=4M,PSRAM=disabled`). |
<!-- ENDO-TWIN-V10-SYNC-END -->
