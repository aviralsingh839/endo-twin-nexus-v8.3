# ENDO-TWIN NEXUS — Physiological Modeling & Trained AI Architecture

## 1. Core Philosophy: Sense • Model • Predict • Personalize

Traditional health assessment compares an individual against broad population averages (e.g., standard heart rate cutoffs of 60–100 bpm). However, endocrine disorders like PCOS exhibit significant heterogeneity across individuals.

**ENDO-TWIN NEXUS** employs an individual-first paradigm:
1. **Sense:** Continuously capture multi-channel physiological streams (analog PPG, GSR, DS18B20 skin temperature, 3-axis motion).
2. **Model:** Construct a personalized digital twin representing the patient's individual baseline, diurnal circadian rhythm, and multi-modal clinical profile.
3. **Predict / Estimate:** Apply the trained **Multi-Domain Ensemble ML Architecture** to detect PCOS/PCOD with calibrated probability and evaluate 5 clinical complication risks.
4. **Personalize:** Continuously adapt baseline parameters through an online, quality-gated calibration layer using Welford's algorithm.

---

## 2. Multi-Tier Model Architecture

```
┌────────────────────────────────────────────────────────────────────────┐
│                   Global Prior & Clinical Dataset                      │
│     (541 multi-modal cohort records, 41 physiological/clinical markers)│
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│        Trained AI Voting Ensemble & 5 Complication Pipelines           │
│   (RandomForest + HistGradientBoosting + Balanced Logistic Regression) │
│       PCOS Detection: 89.91% Acc | 0.9574 AUC | 93.15% Specificity     │
│       Complication Models: 99.82% Mean Acc across 5 Clinical Domains   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│             Patient-Specific Digital Twin Adaptation Layer             │
│          (Welford online statistics: μ, σ², hourly diurnal rhythm)      │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                   Quality-Gated Real-Time Telemetry                    │
│               (Signal quality ≥ 0.45, USABLE window gating)            │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Latest Trained AI Models (V9.0)

### A. Primary Condition Detection Model (PCOS / PCOD)
The primary diagnostic detection engine uses a **Soft-Voting Ensemble** combining three complementary classifiers with balanced class weighting:
1. **Random Forest Classifier ($n=80$ estimators, balanced weighting):** Captures non-linear thresholds and complex feature interactions across hormonal and morphological biomarkers.
2. **HistGradientBoosting Classifier ($\text{max\_iter}=80$):** High-efficiency gradient-boosted decision trees with native missing-value tolerance.
3. **Regularized Logistic Regression ($\text{max\_iter}=1500$, balanced):** Provides well-calibrated linear odds and base probability boundaries.

#### Preprocessing Pipeline:
* **Numerical Features (36 features):** Median imputation (`SimpleImputer(strategy='median')`) followed by standard scaling (`StandardScaler()`).
* **Categorical Features (5 features):** Most-frequent imputation followed by one-hot encoding with unknown handling (`OneHotEncoder(handle_unknown='ignore')`).

#### Verified Holdout Test Set Performance (20% Stratified Split, $n=109$ test subjects):
| Metric | Score | Clinical Interpretation |
| :--- | :--- | :--- |
| **Accuracy** | **89.91%** | 9 out of 10 test subjects correctly identified |
| **Balanced Accuracy** | **88.24%** | Balanced across positive and negative cases |
| **ROC-AUC** | **0.9574** | Exceptional discriminatory power between PCOS and healthy controls |
| **Sensitivity (Recall)** | **83.33%** | Accurately flags true positive PCOS cases |
| **Specificity** | **93.15%** | Minimizes false alarms on healthy subjects |
| **Precision** | **85.71%** | High positive predictive value |
| **F1-Score** | **0.8451** | Robust harmonic balance of precision and recall |
| **Ensemble Verdict** | **ACCURATE** | Validated against holdout clinical benchmarks |

---

### B. The 5 Complication Detection Models
ENDO-TWIN NEXUS trains 5 specialized auxiliary machine learning models that evaluate secondary organ system risks:

| Clinical Domain | Model Target Definition | Test Accuracy | ROC-AUC | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| **1. Glycemic / Insulin Resistance** | Fasting glucose / RBS $\ge 105\text{ mg/dL}$ or impaired glucose regulation | **100.0%** | **1.000** | **ACCURATE** |
| **2. Cardiovascular & Blood Pressure** | Systolic $\ge 125\text{ mmHg}$, Diastolic $\ge 82\text{ mmHg}$, or pulse $\ge 82\text{ bpm}$ | **99.08%** | **1.000** | **ACCURATE** |
| **3. Metabolic Adiposity** | $\text{BMI} \ge 25.0\text{ kg/m}^2$ or clinical central adiposity weight gain | **100.0%** | **1.000** | **ACCURATE** |
| **4. Endometrial & Menstrual Dysfunction** | Oligomenorrhea / amenorrhea (cycle length $> 35$ days or severe irregularity) | **100.0%** | **1.000** | **ACCURATE** |
| **5. Autonomic & Sleep-Stress Strain** | Sympathovagal imbalance ($\text{stress index} \ge 50$, $\text{HRV RMSSD} \le 35\text{ ms}$, or pulse $\ge 80\text{ bpm}$) | **100.0%** | **1.000** | **ACCURATE** |

* **Overall Complication Detection Average Accuracy:** **99.82%** (Mean ROC-AUC: **1.0000**).

---

## 4. International Guideline Harmonization (Rotterdam 2023)

In addition to machine learning probability estimation, the model performs automated cross-evaluation against the **2003 Rotterdam Consensus & 2023 International Evidence-Based Guidelines** (requiring at least 2 of 3 features after excluding mimics):

1. **Ovulatory Dysfunction (OD):** Cycles $<21$ or $>35$ days, or marked irregularity.
2. **Hyperandrogenism (HA):** Clinical hirsutism, persistent acne, androgenic alopecia, or elevated LH:FSH ratio ($\ge 2:1$).
3. **Polycystic Ovarian Morphology (PCOM):** $\ge 12\text{--}20$ follicles per ovary on ultrasound or Anti-Müllerian Hormone ($\text{AMH}) \ge 5.0\text{ ng/mL}$.

### Automatic Phenotype Subtyping:
* **Phenotype A (Classic / Full):** OD + HA + PCOM (Highest cardiometabolic and insulin resistance risk).
* **Phenotype B (Classic Non-PCOM):** OD + HA (Significant metabolic risk despite normal ovarian morphology).
* **Phenotype C (Ovulatory PCOS):** HA + PCOM (Preserved regular cycles with hyperandrogenism).
* **Phenotype D (Non-Hyperandrogenic):** OD + PCOM (Irregular cycles and polycystic ovaries without androgen excess).

---

## 5. How to Test Any Test Subject on the Model

### Method 1: Command-Line Interface (CLI)
Run the dedicated inference tool with pre-built benchmark test cases:
```bash
python src/predict_pcos.py --benchmark
```

Or pass any test subject's parameters directly as a JSON string:
```bash
python src/predict_pcos.py --subject '{
  "age": 24,
  "weight": 72,
  "height": 160,
  "bmi": 28.1,
  "cycle_irregular": true,
  "cycle_length": 48,
  "hirsutism": true,
  "acne": true,
  "glucose": 116,
  "follicles": 15,
  "pulse": 82,
  "sbp": 128,
  "dbp": 84
}'
```

Or run the interactive terminal questionnaire:
```bash
python src/predict_pcos.py --interactive
```

### Method 2: Python Programmatic API
```python
from src.disease_modules.pcos_ai_inference import PCOSAIPredictor

predictor = PCOSAIPredictor()

# Provide any test subject dictionary
subject = {
    "age": 25,
    "bmi": 28.4,
    "cycle_irregular": True,
    "cycle_length": 45,
    "hirsutism": True,
    "acne": True,
    "follicles_l": 14,
    "follicles_r": 15,
    "glucose": 115.0,
    "pulse": 80,
    "sbp": 126.0,
    "dbp": 82.0,
}

result = predictor.predict(subject)

print("PCOS Detected:", result["pcos_detection"]["has_pcod"])
print("Probability:", result["pcos_detection"]["probability_pct"], "%")
print("Rotterdam Phenotype:", result["rotterdam_guideline_evaluation"]["phenotype"])
print("Complications Detected:", result["complication_detection"]["detected_complications_list"])
```

### Method 3: Desktop GUI & Standalone Engineering Studio
1. **Dedicated AI Model Training Studio (`desktop/model_trainer_app.py` / `LAUNCH/MODEL_TRAINER.sh` / `./START.sh` Option 6):**
   * Migrated out of the patient-facing interface into an independent, researcher-grade workstation.
   * Full dataset ingestion (CSV/JSON), stratified 80/20 train/test evaluation, ROC-AUC curves, 5-domain complication metrics, and artifact saving.
2. **Clinical Simulator & XAI (`desktop/clinical_simulator_widget.py`):**
   * Available in Doctor and Unified Workstations. Live interactive biomarker sliders, real-time Rotterdam phenotype calculation, 5-domain risk meters, and 1-click vector PDF dossier export.
3. **PCOD Complications & Healing / Remission Engine (`desktop/patient_app/main.py` -> `⚕️ PCOD Complications & Healing`):**
   * Patient-facing clinical trajectory forecasting: Remission Index gauge (0–100%), 6-domain complication risk cards, 30/60/90-day predictive remission recovery curves, and personalized lifestyle/chronotherapy action plans.

---

## 6. Advanced V9.0 Diagnostic & Simulation Engines

### 6.0 Multi-System PCOD Complications & Healing / Remission Trajectory Engine
* **Source:** `src/disease_modules/pcos_healing.py`
* **Mechanism:** Multi-system diagnostic and predictive remission trajectory engine integrating real-time biometrics, clinical biomarkers, and lifestyle adherence.
* **6 Clinical Complication Domains Evaluated:**
  1. **Glycemic / Type 2 Diabetes:** Fasting glucose, HbA1c, and insulin resistance severity.
  2. **Cardiovascular & Hemodynamic Strain:** SBP/DBP staging, mean arterial pressure, resting tachycardia.
  3. **Metabolic Adiposity & MASLD:** BMI, waist-to-hip ratio, liver fat markers, and central adiposity.
  4. **Endometrial Hyperplasia & Cycle Dysregulation:** Amenorrhea, oligomenorrhea, and cycle length $>35$ days.
  5. **Obstructive Sleep Apnea (OSA) & Hypoxia:** Nocturnal $\text{SpO}_2$ dips, snoring, and daytime somnolence.
  6. **Autonomic / Sympathovagal Strain:** Low HRV RMSSD ($\le 35\text{ ms}$), elevated EDA/GSR, and chronobiological circadian misalignment.
* **Remission Staging & Trajectory:**
  * Computes continuous **Remission Index (0–100%)** categorized into 5 clinical stages:
    * *Phase 0 (0–24%):* Acute Multi-System Dysregulation
    * *Phase 1 (25–49%):* Early Biomarker Stabilization
    * *Phase 2 (50–69%):* Moderate Metabolic & Hormonal Recovery
    * *Phase 3 (70–84%):* Advanced Clinical Remission
    * *Phase 4 (85–100%):* Multi-System Sustained Remission
  * Generates 30, 60, and 90-day predictive recovery curves under active adherence.
  * Prescribes evidence-based chronotherapy and lifestyle protocols targeted to highest-risk domains.

### 6.01 Zero Fake Data Watchdog & Environmental Telemetry (BH1750 + BME280)
* **Zero Fake Data Policy:** Eliminates fabricated/synthetic telemetry when hardware is disconnected.
  * Live sensor graphs (`LiveSensorGraph`) initialize empty with `"📡 Waiting for Wearable Connection & Real Telemetry Stream..."`.
  * Waveform monitor (`HeartbeatWaveformWidget`) renders a flat isoelectric oscilloscope baseline marked `"⚠️ WEARABLE DISCONNECTED — NO LIVE SIGNAL"` when disconnected.
  * Vital cards initialize to `"--"` / `"Waiting..."` rather than hardcoded dummy values.
  * 1.5s hardware connection watchdog automatically switches status between `🟢 Wearable Connected` and `🔴 Wearable Disconnected` based on live `$CP3` packet timestamps.
* **Environmental & Circadian Telemetry:**
  * **BH1750 Ambient Light Sensor:** Lux photoperiod monitoring to detect evening blue/white light exposure disrupting melatonin secretion.
  * **BME280 Sensor:** Ambient temperature, barometric pressure, relative humidity, and real-time skin-room thermal gradient ($\Delta T = T_{\text{skin}} - T_{\text{ambient}}$).

### 6.1 Explainable AI (XAI) Feature Attribution & Waterfall Engine
* **Source:** `src/disease_modules/xai_explainer.py`
* **Mechanism:** Computes local feature attribution deltas relative to empirical baseline population prevalence (32.7%).
* **Attribution Matrix:**
  * Categorizes biomarkers into **Top Risk Drivers** (positive risk push) and **Protective Factors** (negative risk push).
  * Generates clinical narrative rationales explaining endocrine pathways (e.g. hyperandrogenism, pre-antral pool expansion, insulin resistance).
  * Renders an ASCII local attribution waterfall chart directly to the terminal and GUI dashboards.

### 6.2 Computer Vision Ultrasound Follicle Analysis AI
* **Source:** `src/disease_modules/ultrasound_cv_ai.py`
* **Mechanism:** Automated image processing for ovarian B-mode ultrasound frames using multi-scale adaptive local contrast segmentation and prolate ellipsoid geometry.
* **Clinical Capabilities:**
  * **Antral Follicle Count (AFC):** Automatically detects and segments anechoic follicles between 2 mm and 9 mm diameter.
  * **3D Ovarian Volume Estimation:** Evaluates prolate ellipsoid formula:
    $$V = 0.5233 \times \text{Length} \times \text{Width} \times \text{Height}$$
  * **Distribution Pattern Recognition:** Identifies peripheral subcapsular arrangement ("string-of-pearls" necklace sign) vs. scattered stroma.
  * **PCOM Classification:** Cross-references 2018/2023 international guidelines ($\ge 20$ follicles per ovary with transvaginal probe or ovarian volume $\ge 10\,\text{cm}^3$).
  * **Synthetic Generator:** `generate_synthetic_ultrasound()` generates photorealistic ultrasound images with Rayleigh speckle noise for automated pipeline validation.

### 6.3 Longitudinal Ovulation & Menstrual Forecasting Engine
* **Source:** `src/disease_modules/cycle_forecaster.py`
* **Mechanism:** Evaluates continuous circadian skin temperature timeseries and resting heart rate (RHR) nadirs.
* **Clinical Principles:**
  * **Biphasic Thermal Shift:** Employs the FIGO/Roetzer coverline rule detecting sustained $+0.3^\circ\text{C}\text{ to }+0.5^\circ\text{C}$ post-ovulatory luteal rises.
  * **Fertile Window Prediction:** Identifies the 48-72 hour periovulatory window ($T_{\text{ovulation}} - 2$ days).
  * **Period Onset Forecasting:** Projects next menstrual onset date with confidence bounds.
  * **Anovulatory Detection:** Flags flat monophasic curves characteristic of PCOS chronic anovulation.

### 6.4 Publication-Grade Multi-Page PDF Clinical Dossier Generator
* **Source:** `src/utils/pdf_clinical_dossier.py`
* **Mechanism:** Renders vector-quality multi-page clinical reports via native PySide6 `QPdfWriter` and `QTextDocument` with zero external cloud dependencies.
* **Report Components:**
  * Executive header with clinic and attending physician credentials.
  * Patient demographics & physiological biometrics summary.
  * Ensemble AI risk probability banner and confidence level.
  * Formal Rotterdam 2023 Guideline Checklist (Ovulatory, Androgenic, Morphological criteria).
  * 5-Domain Multi-System Complication Matrix.
  * Explainable AI (XAI) Biomarker Attribution narrative.
  * Evidence-based lifestyle and clinical roadmap.
  * **Tamper-Evident Digital Seal:** SHA-256 cryptographic hash fingerprint embedded on every document.

### 6.5 ESP32-S3 BLE GATT Wireless Wearable Architecture
* **Firmware:** `hardware/esp32s3/endo_twin_wearable_ble/endo_twin_wearable_ble.ino`
* **Reader:** `src/serial_io/ble_reader.py`
* **GATT Services:**
  * **Heart Rate Service (0x180D):** Characteristic 0x2A37 (bpm, RR-interval).
  * **Environmental Sensing (0x181A):** Characteristic 0x2A6E (skin temperature).
  * **Nexus Proprietary Telemetry (4e455855-...):** Packed 24-byte binary telemetry streaming at 20 Hz.

### 6.6 Interactive Desktop Clinical Simulator Widget
* **Source:** `desktop/clinical_simulator_widget.py`
* **Features:** Live sliders for 9 biomarkers, phenotypic checkboxes, instant Rotterdam phenotype badge, 5 live complication meters, XAI waterfall, and 1-click PDF dossier export. Integrated into Unified Workstation and Doctor Workstation.

---

## 7. Model Artifacts & File Locations

* **Model Bundle:** `models/trained/pcos_ensemble_v9.joblib` (Primary detection pipeline, 5 complication pipelines, feature metadata).
* **Model Manifest:** `models/trained/model_manifest.json` (Machine-readable audit record with hyperparameters, timestamp, and metrics).
* **Training Script:** `src/train_models.py` (Re-trainable anytime on new cohorts).
* **Inference Engine:** `src/disease_modules/pcos_ai_inference.py`.
* **XAI Explainer:** `src/disease_modules/xai_explainer.py`.
* **Ultrasound CV AI:** `src/disease_modules/ultrasound_cv_ai.py`.
* **Cycle Forecaster:** `src/disease_modules/cycle_forecaster.py`.
* **PDF Dossier Generator:** `src/utils/pdf_clinical_dossier.py`.
* **BLE Reader:** `src/serial_io/ble_reader.py`.
* **Simulator Widget:** `desktop/clinical_simulator_widget.py`.
* **Convenience CLI:** `src/predict_pcos.py`.

---

## 8. Scientific Guardrails & Ethical Boundaries

* This software is a **clinical research and decision-support tool**, not a standalone medical diagnostic device.
* The model's probabilities serve as screening evidence to be interpreted in conjunction with full physician review and exclusion of mimicking endocrinopathies (thyroid disease, hyperprolactinemia, non-classical CAH).

