# ENDO-TWIN NEXUS V11 — Multimodal AI Digital Hormone Twin & Research Dynamics

> **Research / Risk-Screening Innovation Prototype (V11.0 Final Engineering Hybrid)**  
> *Not a medical device. Not clinically validated. Does not produce a medical diagnosis.*  
> *Clinical decisions must be made by qualified healthcare professionals.*  
> **New in V11:** Consolidated 4-module [`src/research_dynamics/`](src/research_dynamics/) (ENDO-ECHO recovery precision, ENDO-SYNC lag/Morlet wavelet/EDI, ENDO-FORECAST Kalman/BOCPD/Ridge VAR, Longitudinal DES, ENDO-QUERY VoI, A–H grouped nested CV with Bonferroni paired contrasts, schema-v2 lab/DES store), leakage-free [`honest_eval.py`](src/evaluation/honest_eval.py), auditable LAC conformal calibration, and 29-byte BLE telemetry decoding. See [**`docs/V11_TECHNICAL_REFERENCE.md`**](docs/V11_TECHNICAL_REFERENCE.md).

## 🚀 Run it

```bash
make bootstrap && make run      # → http://127.0.0.1:8765  (login gate first)
make doctor                     # → clinician workstation, role-gated
make run-tls                    # → HTTPS with a generated self-signed cert
make test-fast                  # → login + AI engines + UI + boundary tests (~15 s)
```

**Secure login is on by default.** Passwords are salted scrypt verifiers, the account store is
AES-GCM encrypted at rest (`data/auth/`, `0600`), sessions are opaque `HttpOnly; SameSite=Strict`
cookies, identity comes from the session (never the request body), `/api/doctor/*` requires the
doctor role, 5 failed logins lock the account for 60 s, account creation requires an explicit
research-prototype consent, and Settings → *Delete Account & Data* erases the account and its records. `--tls` encrypts transport for
mobile/LAN clients. Details and the one honest gap: [`QUICKSTART.md`](QUICKSTART.md).


---

## 🏆 CBSE National Science Exhibition (2026–2027) Official Suite

This project has been developed for the **CBSE Science Exhibition (Senior Category, Classes XI–XII)** under the sub-theme *Health, Hygiene & Biomedical Technologies / Digital Healthcare Innovations*.

| Document | Purpose / Audience | Link |
| :--- | :--- | :--- |
| **V11 Technical Reference** | Consolidated V11 Final Engineering architecture, ML rigor & CLI | [**`docs/V11_TECHNICAL_REFERENCE.md`**](docs/V11_TECHNICAL_REFERENCE.md) |
| **V11 22-Slide Presentation Deck** | Publication-grade 16:9 PPTX & interactive HTML keynote deck | [**`ENDO_TWIN_NEXUS_V11_Presentation.pptx`**](ENDO_TWIN_NEXUS_V11_Presentation.pptx) / [**`HTML`**](ENDO_TWIN_NEXUS_V11_Presentation.html) |
| **V11 Two-Speaker Script** | 22-Slide equal 50/50 presenter script (Aviral & Swapnil) | [**`09_TWO_SPEAKER_SCRIPT_AVIRAL_AND_SWAPNIL_V11.md`**](docs/cbse_exhibition_2026_2027/09_TWO_SPEAKER_SCRIPT_AVIRAL_AND_SWAPNIL_V11.md) |
| **Project Synopsis** | Official CBSE 2-3 page proforma entry | [**`01_CBSE_EXHIBITION_PROJECT_SYNOPSIS.md`**](docs/cbse_exhibition_2026_2027/01_CBSE_EXHIBITION_PROJECT_SYNOPSIS.md) |
| **Investigatory Project File** | 13-Chapter Comprehensive Senior School Report | [**`02_CBSE_INVESTIGATORY_PROJECT_REPORT.md`**](docs/cbse_exhibition_2026_2027/02_CBSE_INVESTIGATORY_PROJECT_REPORT.md) |
| **Scientific Research Paper** | IEEE-formatted publication-grade research paper | [**`03_RESEARCH_PAPER_ENDO_TWIN_NEXUS.md`**](docs/cbse_exhibition_2026_2027/03_RESEARCH_PAPER_ENDO_TWIN_NEXUS.md) |
| **Development Progress History** | Chronological engineering evolution (V1.0 → V11.0) | [**`04_DEVELOPMENT_PROGRESS_HISTORY_COMPLETE.md`**](docs/cbse_exhibition_2026_2027/04_DEVELOPMENT_PROGRESS_HISTORY_COMPLETE.md) |
| **Showcase & Presenter Guide** | Easy-language walkthrough, pitches, analogies & Q&A | [**`05_SHOWCASE_AND_PRESENTER_GUIDE.md`**](docs/cbse_exhibition_2026_2027/05_SHOWCASE_AND_PRESENTER_GUIDE.md) |
| **Tri-Fold Display Board Plan** | 4ft × 3ft booth graphics, typography & table layout | [**`06_CBSE_EXHIBITION_TRIFOLD_DISPLAY_BOARD_PLAN.md`**](docs/cbse_exhibition_2026_2027/06_CBSE_EXHIBITION_TRIFOLD_DISPLAY_BOARD_PLAN.md) |
| **Teacher Guide & Scoring Rubric** | 100-mark rubric alignment & NCERT curriculum links | [**`07_CBSE_TEACHER_AND_JUDGING_RUBRIC_GUIDE.md`**](docs/cbse_exhibition_2026_2027/07_CBSE_TEACHER_AND_JUDGING_RUBRIC_GUIDE.md) |
| **Presentation Deck & Script** | Master exhibition deck outline & speaker notes | [**`08_PRESENTATION_SLIDES_AND_SPEAKER_SCRIPT.md`**](docs/cbse_exhibition_2026_2027/08_PRESENTATION_SLIDES_AND_SPEAKER_SCRIPT.md) |
| **Documentation Master Index** | Executive summary & directory map | [**`docs/cbse_exhibition_2026_2027/README.md`**](docs/cbse_exhibition_2026_2027/README.md) |

---

## 1. Project Overview

**ENDO-TWIN NEXUS** is a local-first physiological modeling and digital twin ecosystem designed for non-invasive PCOS/PCOD risk pre-screening and longitudinal health monitoring.

### Core Philosophy:
$$\text{Sense} \longrightarrow \text{Model} \longrightarrow \text{Predict} \longrightarrow \text{Personalize}$$

* **Sense:** Continuous telemetry from wearable multi-modal sensors (analog PPG, GSR, DS18B20 skin temperature, 6-DoF motion).
* **Model:** Establish patient-specific physiological reference baselines rather than relying solely on arbitrary population averages.
* **Predict / Estimate:** Evaluate incoming observations as deviations ($Z$-scores) relative to the patient's own historical baseline.
* **Personalize:** Online calibration layer (Welford algorithm) continuously adapts baseline parameters while strictly preserving patient data isolation.

---

## 2. System Architecture

```
                    ENDO-TWIN NEXUS PLATFORM ARCHITECTURE

  ┌────────────────────────────────────────────────────────────────────────┐
  │                           WEARABLE SENSORS                             │
  │   ESP32-S3 (Analog PPG GPIO4, GSR GPIO5, DS18B20 GPIO6, MPU6050 I2C)    │
  └───────────────────────────────────┬────────────────────────────────────┘
                                      │ $CP3 CRC Telemetry (USB / Wi-Fi TCP)
                                      ▼
  ┌────────────────────────────────────────────────────────────────────────┐
  │                 STREAMING SIGNAL & FEATURE PROCESSOR                   │
  │    Adaptive Filtering • HRV (RMSSD/SDNN) • IMU Posture • Skin Temp     │
  └───────────────────────────────────┬────────────────────────────────────┘
                                      │
              ┌───────────────────────┴───────────────────────┐
              ▼                                               ▼
  ┌───────────────────────────────┐               ┌───────────────────────────────┐
  │      LOCAL SQLITE & STORE     │               │   DIGITAL TWIN SELF-LEARNER   │
  │   18 Tables • Foreign Keys    │               │  Welford Online Mean & Std    │
  │   Patient Data Isolation      │               │  60s Gated Baseline Capture   │
  └───────────────┬───────────────┘               └───────────────┬───────────────┘
                  │                                               │
                  └───────────────────────┬───────────────────────┘
                                          │
                  ┌───────────────────────┴───────────────────────┐
                  ▼                                               ▼
┌───────────────────────────────────┐           ┌───────────────────────────────────┐
│        PATIENT WORKSTATION        │           │        DOCTOR WORKSTATION         │
│  (PySide6 Modern Dark UI • 8 Tabs)│           │ (PySide6 Clinical UI • 10 Tabs)   │
│  Dashboard • Digital Twin • Trends│           │ Roster • Profile • Timeline • Lab │
└───────────────────────────────────┘           └───────────────────────────────────┘
```

---

## 3. Verified Hardware Pinout Table

Wiring matches `hardware/esp32s3/endo_twin_wearable/endo_twin_wearable.ino`:

| Component / Sensor | Function / Metric | ESP32-S3 Pin | Power | Protocol | Address / Details |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Analog PPG Sensor** | Pulse Waveform & HRV (RMSSD/SDNN) | **GPIO4** | 3.3V | Analog ADC (ADC1_CH3) | Median filtered |
| **GSR / EDA Sensor** | Electrodermal Skin Conductance | **GPIO5** | 3.3V | Analog ADC (ADC1_CH4) | Tonic / Phasic |
| **DS18B20 Temp Sensor** | Precision Skin Temperature | **GPIO6** | 3.3V | 1-Wire Bus | 4.7kΩ pull-up to 3.3V |
| **MPU6050 6-DoF IMU** | 3-axis Accelerometer + Gyroscope | **SDA: GPIO8, SCL: GPIO9** | 3.3V | I2C | Address `0x68` (or `0x69`) |
| **BME280 Environmental** | Room Temp, Humidity, Pressure | **SDA: GPIO8, SCL: GPIO9** | 3.3V | I2C (Optional) | Address `0x76` (or `0x77`) |
| **BH1750 Ambient Light** | Ambient Circadian Illuminance | **SDA: GPIO8, SCL: GPIO9** | 3.3V | I2C (Optional) | Address `0x23` (or `0x5C`) |
| **Board Status LED** | Connection & Heartbeat Pulse | **LED_BUILTIN** | Internal | Digital Output | Active telemetry blink |

---

## 4. Quick Start & Running the Platform

Launch the master interactive console:
```bash
./START.sh
```

### Direct Launcher Commands:
* **Dedicated Patient Workstations (Per Disease Branch):**
  ```bash
  # 1. PCOS & Reproductive-Endocrine Patient Twin Cockpit:
  ./START.sh patient-pcos
  
  # 2. Endometriosis & Adenomyosis Patient Lesion & Flare Cockpit:
  ./START.sh patient-endo
  
  # 3. Type 2 Diabetes & Cardiometabolic Glycemic & HOMA-IR Cockpit:
  ./START.sh patient-diabetes
  
  # 4. POTS & Autonomic Dysregulation Orthostatic Active Stand Cockpit:
  ./START.sh patient-pots
  
  # 5. Thyroid & Basal Metabolism Diurnal Temperature & RMR Cockpit:
  ./START.sh patient-thyroid
  ```
* **Patient Workstation (Interactive Branch Picker & Live Auto-Detect):**
  ```bash
  ./START.sh patient             # General Live Auto-Detect
  ./START.sh patient-demo        # Simulation Demo
  ./START.sh patient <branch>    # Direct dynamic branch route
  ```
* **Doctor Workstation (Unified Multi-Branch Cockpit & Cross-Disease Roster):**
  ```bash
  ./START.sh doctor
  ```
* **Standalone AI Model Training Studio (Dedicated App):**
  ```bash
  ./START.sh model-trainer
  # Or: ./LAUNCH/MODEL_TRAINER.sh
  ```
* **Unified Clinical & Engineering Workstation:**
  ```bash
  ./START.sh unified
  ```
* **100%-Offline Stitch Bio-Telemetry Native Desktop Workstations (New in V11):**
  ```bash
  ./LAUNCH/STITCH_APP.sh            # Stitch Patient Workstation (live hardware + optional Cloud Sync)
  ./LAUNCH/STITCH_APP_DEMO.sh       # Stitch Patient Workstation (explicit labeled Demo stream)
  ./LAUNCH/STITCH_DOCTOR.sh         # Stitch Doctor Clinical Workstation
  ./LAUNCH/STITCH_SELF_LEARNING.sh  # Stitch Self-Learning Twin Setup
  ```
* **V11 Research Dynamics CLI (`src/research_dynamics/`):**
  ```bash
  # A-H participant-grouped nested CV ablation with Bonferroni paired contrasts:
  .venv/bin/python -m scripts.research_v11_cli ablation <cohort.csv> <config.json> <results.json>

  # Synthetic dual-precision adaptive acquisition benchmark (sampling proxy only):
  .venv/bin/python -m scripts.research_v11_cli simulate --seed 42 --replicates 20
  ```
* **Self-Learning Personal Model:**
  ```bash
  ./START.sh self-learning
  ```
* **Run Automated Tests (42 Pytest Test Suites):**
  ```bash
  ./START.sh test
  # Or targeted V11 + core integrity suites:
  .venv/bin/pytest -q tests/test_v11_research_suite.py tests/test_honest_evaluation.py tests/test_stitch_ui_app.py
  ```

---

## 5. Trained AI Screening Models & Honest Evaluation

> **Clinical Evaluation Notice:** Retrospective evaluation on the public Kaggle PCOS cohort (`data/public/PCOS_data.csv`, Kerala, India, $N=541$; 177 PCOS+, 364 Normal Controls). Single cohort, no external validation yet. Intended strictly for non-invasive risk screening and clinical decision support under clinician supervision. Does not provide a standalone primary medical diagnosis.

All models are audited via **Repeated Stratified 5x5 Cross-Validation (25 folds, zero test-fold leakage)** with empirical 95% bootstrap confidence intervals:

* **Tier A: Wearable-Feasible + Clinical Symptoms (15 features, zero labs / ultrasound):**
  * **ROC-AUC:** **`0.8961`** (95% CI: `[0.8641, 0.9231]`)
  * **Balanced Accuracy:** **`82.6%`** | **PR-AUC:** **`0.8212`**
  * **Sensitivity @ 90% Specificity:** **`75.7%`** | **ECE:** **`0.0445`**
  * **Clinical Gate Verdict:** **`PASS`** — but see the criterion ablation below: Tier A is **not a screening claim**.
* **Tier B: Tier A + Laboratory Biomarkers (22 features, AMH/LH/FSH/TSH/PRL/RBS/Vit D):**
  * **ROC-AUC:** **`0.8957`** (95% CI: `[0.8628, 0.9234]`) | Gate Verdict: **`PASS`**
  * *Honest finding: Tier B is statistically indistinguishable from Tier A — labs without imaging add no discrimination in this cohort. Reported, not hidden.*
* **Tier C: Tier B + Ultrasound Morphology (25 features, Antral Follicles & Endometrium):**
  * **ROC-AUC:** **`0.9600`** (95% CI: `[0.9422, 0.9746]`) | Gate Verdict: **`PASS`**
  * *Incorporation bias: follicle counts are themselves a Rotterdam criterion, so 0.96 is measured with part of the answer in the input. Not a screening claim.*
  * *Note: Antral follicle count defines Rotterdam diagnosis, explaining the metric jump. Tier A represents genuine wearable screening capability.*
* **Secondary Conditions (Transparent Clinical Guideline Engines):**
  * **Type 2 Diabetes & Insulin Resistance:** ADA 2024 Standards of Care rule flag.
  * **Hypertension & Cardiovascular Strain:** ACC/AHA 2017 Blood Pressure guideline flag.
  * **Metabolic Syndrome & Central Adiposity:** NCEP-ATP III / IDF Consensus criteria flag.
  * **Hypothyroidism:** ATA Guideline mandate (`NEEDS TSH LAB TEST`). (Removes circular ML predicting rules from their own inputs).

### Criterion Ablation: why Tier A is triage, not screening

Pre-registered at `docs/PREREGISTRATION_CRITERION_ABLATION.md` (`3b444d7`) **before** any result existed; artefact in `models/trained/criterion_ablation.json`, enforced by `tests/test_criterion_ablation.py`.

Tier A contains `Cycle(R/I)` (Rotterdam criterion 1) and `hair growth` / `Pimples` (criterion 2 proxies). Meeting 2 of 3 criteria is diagnostic, so the ablation removes those blocks on the same frozen 25 folds:

| Run | Features | ROC-AUC (95% CI) | Sens@90% spec | ΔAUC vs R0 |
|---|---|---|---|---|
| `R0` full Tier A | 15 | 0.8949 (0.8637–0.9233) | 0.7345 | — |
| `R1` − cycle block | 13 | 0.8726 (0.8356–0.9043) | 0.7175 | 0.0223 |
| `R2` − hyperandrogenism block | 12 | 0.8643 (0.8283–0.8970) | 0.6045 | 0.0306 |
| `R3` − **both** (primary) | 10 | **0.8348 (0.7966–0.8702)** | **0.5480** | 0.0601 |
| `R4` vitals only | 6 | 0.6668 (0.6174–0.7154) | 0.2655 | 0.2281 |
| `B1only` vitals + cycle | 8 | 0.7531 (0.7101–0.7940) | 0.3898 | 0.1418 |
| `B2only` vitals + HA | 9 | 0.8077 (0.7648–0.8487) | 0.4915 | 0.0872 |
| `Rule0` irregular ∧ (hair ∨ acne) | 0 | — | 0.4915 (spec 0.9231) | — |

**Pre-registered verdict: `FAIL`.** Removing both criterion blocks costs only 0.060 AUC (Signal-Lost Fraction 0.15), so the 0.896 was *not* materially criterion-inflated — but the criterion-free model drops to 0.548 sensitivity at 90% specificity and misses the pre-existing gate (≥0.60). Both models therefore fail the *screening* frame, for different reasons:

* Tier A passes the validation gate but is **criterion-assisted pre-ultrasound triage** — 2 of its 15 inputs are the diagnostic criteria themselves.
* The criterion-free surrogate `R3` = **0.8348 (0.7966–0.8702)** is reported as **`NOT validated as screening`**: respectable discrimination, insufficient sensitivity at the specificity a screen requires.

Operational number to quote: **0.735 sensitivity at 90% specificity, on top of an irregular-cycle history** — not "0.896 screening".

**Accuracy saturation (measured, not asserted):** on the same frozen folds, 3-seed probability averaging moved AUC by −0.0009 (95% CI −0.0024 to +0.0007), four engineered vitals features (pulse pressure, MAP, BMI×WHR, age×BMI) by −0.0016 (−0.0052 to +0.0017), and both together by −0.0016. All CIs include zero. There is no honest accuracy headroom left on N=541; a higher number on this dataset would come from leakage, not modelling.

### How to Test Any Test Subject:
```bash
# 1. Run pre-packaged benchmark clinical scenarios with Explainable AI (XAI) Waterfall:
python src/predict_pcos.py --benchmark

# 2. Test a custom test subject via JSON:
python src/predict_pcos.py --subject '{"age": 24, "bmi": 28.1, "cycle_irregular": true, "cycle_length": 48, "hirsutism": true, "glucose": 116, "follicles": 15}'

# 3. Run Computer Vision Ultrasound Follicle Analysis AI:
python -m src.disease_modules.ultrasound_cv_ai

# 4. Run Longitudinal Ovulation & Cycle Forecaster:
python -m src.disease_modules.cycle_forecaster

# 5. Generate Publication-Grade Vector PDF Clinical Dossier (SHA-256 seal):
python -m src.utils.pdf_clinical_dossier

# 6. Test ESP32-S3 BLE GATT Wireless Telemetry Stream:
python -m src.serial_io.ble_reader

# 7. Launch interactive terminal questionnaire:
python src/predict_pcos.py --interactive

# 8. Re-train models anytime:
python src/train_models.py
```

---

## 6. Workstation Navigation Architecture

### Patient Workstation (Clean Patient-Centric Architecture):
1. **Dashboard:** Patient ID, connection watchdog badge (`🟢 Wearable Connected` / `🔴 Wearable Disconnected`), live vital cards, **BH1750 Circadian Photoperiod & BME280 Ambient Environmental Telemetry card**, and real-time live graph.
2. **My Digital Twin:** Conceptual physiological twin explanation, anthropometric profile, learned baseline distribution ($\mu \pm \sigma$), circadian profiles, and confidence indicators.
3. **Live Monitoring:** Wearable connection manager, real-time flatline/active waveform monitor, and sensor health checks.
4. **Wearable Device:** Port selector, hardware auto-discovery, and raw packet diagnostics.
5. **Data Logger:** Session telemetry recording and CSV data exports.
6. **Cycle & Symptoms:** Menstrual cycle tracker, symptom logging, and luteal phase thermal shift tracking.
7. **AI Health Risk:** Risk pre-screening assessments and clinical confidence indicators.
8. **⚕️ PCOD Complications & Healing:** Multi-system Remission Index (0–100%), 6-domain complication risk cards (Glycemic, Cardiovascular, Adiposity/MASLD, Endometrial, Sleep Apnea, Autonomic), 30/60/90-day predictive recovery curves, and personalized chronotherapy protocols.
9. **Doctor Insights:** Physician notes and clinical recommendations.
10. **My Reports:** Patient summary report generator with HL7 FHIR R4 export.
11. **Settings:** Preferences and local database backups.

*(Note: Developer model training and accuracy auditing have been migrated out of the Patient Workstation to the standalone studio `LAUNCH/MODEL_TRAINER.sh`)*.

### Standalone AI Model Training Studio (`LAUNCH/MODEL_TRAINER.sh`):
* Dedicated engineering & clinical research application (`desktop/model_trainer_app.py`).
* Train and evaluate primary PCOS ensemble and 5 complication models on custom datasets (CSV/JSON).
* Live holdout testing on arbitrary test cases with cumulative accuracy auditing.
* Confusion matrix, ROC-AUC curves, and 1-click model artifact export (`.joblib`, `.json`).

### Zero Fake Data & Disconnected Watchdog:
* **Strict Zero-Fabrication Policy:** When the wearable is disconnected, waveforms render a flat isoelectric oscilloscope baseline marked `"⚠️ WEARABLE DISCONNECTED — NO LIVE SIGNAL"`.
* Metric cards display `"--"` / `"Waiting..."` instead of synthetic dummy values.
* An automatic 1.5s packet watchdog in live mode monitors `$CP3` packet timestamps, ensuring that telemetry is only rendered when authentic hardware signals are streaming.

### Doctor Workstation (10 Navigation Sections):
1. **Dashboard:** Clinical summary, patient cards with risk tiers, recent assessments, and quality alerts.
2. **Patients:** Comprehensive patient roster, search & filter, add patient dialog, and selection.
3. **Patient Profile:** Anthropometrics, medical history, clinical follow-up notes, and baseline vs current.
4. **Monitoring:** Deep sensor telemetry inspection and individual channel diagnostics.
5. **Timeline:** Longitudinal chronological events, sessions, and notable physiological shifts.
6. **Trends:** Observed measurements vs patient's own historical baseline (never comparing Patient A vs Patient B).
7. **Digital Twin:** Multi-modal fusion output, chrono-metabolic fingerprint, and follicle morphology analysis.
8. **Reports:** Clinical review report generator with HL7 FHIR R4 Bundle export.
9. **Device:** Hardware diagnostic center, baud rate, packet CRC integrity rate, and I2C scan status.
10. **Settings:** Doctor role verification, system preferences, and audit logs.

---

## 7. Flashing the Wearable Firmware

Ensure Arduino CLI is installed with ESP32 board definitions:
```bash
# Option A: ESP32-S3 BLE Wearable (40 Hz smooth PPG, real peak-detected HR/RR, zero fake BPM, non-blocking DS18B20)
arduino-cli compile --fqbn esp32:esp32:esp32s3:FlashSize=4M,PSRAM=disabled hardware/esp32s3/endo_twin_wearable_ble
arduino-cli upload -p /dev/ttyACM0 --fqbn esp32:esp32:esp32s3:FlashSize=4M,PSRAM=disabled hardware/esp32s3/endo_twin_wearable_ble

# Option B: ESP32-S3 Wi-Fi TCP + USB Serial Wearable ($CP3)
arduino-cli compile --fqbn esp32:esp32:esp32s3:FlashSize=4M,PSRAM=disabled hardware/esp32s3/endo_twin_wearable
arduino-cli upload -p /dev/ttyACM0 --fqbn esp32:esp32:esp32s3:FlashSize=4M,PSRAM=disabled hardware/esp32s3/endo_twin_wearable
```

---

## 8. Android Native Apps V10.0 (Kotlin + Jetpack Compose)

The mobile ecosystem includes native Kotlin + Jetpack Compose + Material 3 applications located in:
* `android/patient` — **V10.0 Patient Mobile Companion** (Velvet Lavender Dark ↔ Pastel Light theme, all 5 disease branches with SHAP drivers + 28-day ODE simulator, 28-day cycle wheel, symptom logger, ultrasound/lab entry, FHIR R4 export, real 40 Hz ESP32-S3 BLE GATT client with zero fake/synthetic data, live Vercel Gemini AI chat, and Cloud Sync login for remote Doctor sync)
* `android/doctor` — Doctor Mobile Companion

### Build Commands:
```bash
cd android/patient && ./gradlew assembleDebug --no-daemon
# Or build all APKs:
./setup_android.sh
./build_apks.sh all
```
Generated debug APK: `DIST/android/ENDO_TWIN_NEXUS_Patient_V10.apk` (`adb install -r "DIST/android/ENDO_TWIN_NEXUS_Patient_V10.apk"`).

---

## 9. Cloud Sync, Remote Doctor Mode & Live Gemini Website (V10.0)

* **Interactive Showcase Website (`showcase/`) + Live Gemini AI:**
  * Local server + Gemini proxy: `./LAUNCH/SHOWCASE.sh` (runs `showcase/server.py`, reads `GEMINI_API_KEY` from git-ignored `.env`, defaults to `gemini-3.5-flash-lite`, with automatic offline TF-IDF ML fallback).
  * Free Vercel deployment: `showcase/api/chat.js` + `showcase/.vercelignore` (deploy with Root Directory = `showcase` and `GEMINI_API_KEY` in Vercel Environment Variables).
* **Isolated Cloud Sync & Server-Compute Backend (`cloud_sync_server/`):**
  * Zero-dependency Python + SQLite server (`cloud_sync_server/app.py`, deployed free on Render at `https://endo-twin-nexus-v10.onrender.com`).
  * **PC Self-Learning Onboarding (`src/personal_twin/onboarding.py` Tab 5):** Enter a Username, Password (salted PBKDF2-SHA256), and optional Doctor Username when creating a self-learned profile to sync immediately to the cloud server.
  * **Mobile App ↔ Cloud ↔ Remote Doctor PC:** Patients log in on Android at home with the same Username + Password to pull their PC self-learned baseline, compute 5-branch screenings using personal Z-scores, and auto-upload live ESP32-S3 BLE vitals.
  * **Doctor Workstation Cloud Remote Mode:** Launch `./LAUNCH/DOCTOR_PC.sh` → choose **`Open Cloud Remote`** (zero USB hardware needed) → log in under **Cloud Patients** to inspect linked remote patients, exact Patient IDs (`PT-...`), baselines, and live mobile BLE telemetry.

---

## 10. Automated Testing & Quality Assurance

All unit and integration tests are verified and passing cleanly:
```bash
.venv/bin/pytest -ra
.venv/bin/pytest tests/test_showcase_website.py cloud_sync_server/test_cloud_sync.py -v
```
Test suite verifies:
* CP3 packet parser round-trip & CRC integrity
* Patient isolation & zero cross-contamination (local SQLite & Cloud Sync)
* Modular sensor manager & missing-sensor fallback
* HL7 FHIR R4 export & validation
* Global i18n & WHO regional benchmark adjustments
* Personal baseline capture & Welford model adaptation
* Showcase Gemini proxy & Cloud Sync end-to-end auth/Z-score computation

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
