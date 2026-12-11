# Testing, Run Commands & Utility Scripts

> Use this file to run the exact targeted test or command without searching `tests/` or `scripts/`.

---

## 1. Running Tests (`pytest`)

Config in `pytest.ini`: `testpaths = tests`, `addopts = -ra`, `pythonpath = . src`.
Always prefer running **targeted** test files first, then the full suite when needed:

```bash
# Activate or use workspace venv directly
.venv/bin/pytest tests/<test_file>.py -q
# Full suite
.venv/bin/pytest -q
```

#### Categorized Test Suite Map (`tests/` — 45 files)

**Disease Branches & AI Models**
- `tests/test_criterion_ablation.py` — **Pre-registered Tier A criterion ablation** (decision rule applied verbatim to `models/trained/criterion_ablation.json`; no refit, ~4 s)
- `tests/test_pcos_model_honesty_v12.py` — **V12.0 Pure-Software Honesty, Tier A/B/C Conformal Routing, Cycle(R/I) & Bleeding Separation, C-VoI Triage, Longitudinal Tracking & Continuous ODE**
- `tests/test_disease_branches.py` — 5 disease branches (PCOS, Endo, Diabetes, POTS, Thyroid)
- `tests/test_disease_modules.py` — Core disease modules
- `tests/test_ai_model_upgrades_v95.py` — V9.5 AI upgrades (Multimodal, Neural ODE, DiCE, Survival, Bayesian, OCR)
- `tests/test_patient_app_ai_upgrades.py` — Patient App AI upgrade widgets
- `tests/test_pcos_healing.py` — Honest PCOS/PCOD longitudinal tracking & guideline complications
- `tests/test_patient_metrics_and_pcod.py` — Patient metrics & PCOD
- `tests/test_honest_evaluation.py` — V12.0 leakage-free honest evaluation gates, Split-Conformal & bootstrap CIs
- `tests/test_v11_research_suite.py` — V11 Final Engineering research dynamics (ECHO, SYNC, wavelet, VAR forecast, DES, grouped CV, store v2, 29-byte BLE)
- `tests/test_model_training_augmented.py` — Augmented model training pipeline
- `tests/test_model_trainer_tab.py` — Model Trainer UI widget
- `tests/test_fusion.py` — Multimodal fusion engine
- `tests/test_chrono_metabolic.py` — Chrono-metabolic fingerprinting
- `tests/test_science_v861.py` — V8.6.1 scientific methods
- `tests/test_validation.py` — Validation checks

**Personal Twin, Baselines & Isolation**
- `tests/test_personal_twin.py` — Personal twin adaptive model & profile store
- `tests/test_baseline.py` — Personal baseline engine
- `tests/test_longitudinal.py` — Longitudinal engine
- `tests/test_endo_twin_isolation.py` — ENDO-TWIN platform isolation
- `tests/test_multi_patient_isolation.py` — Multi-patient data isolation (critical!)

**Desktop UI & Workstations**
- `tests/test_all_disease_tabs_verification.py` — All 5 disease tabs verification
- `tests/test_doctor_workstation_and_10min_wear.py` — Doctor workstation & 10-min wear diagnostic
- `tests/test_design_system_ui.py` — Design system widgets & unit conversion
- `tests/test_workstations.py` — General workstation tests
- `tests/test_v86_workstations.py` — V8.6 workstations
- `tests/test_upgrades_v9.py` — V9 upgrades
- `tests/test_website_portal.py` — Website portal (previous `website/`)
- `tests/test_showcase_website.py` — Interactive project showcase website (`showcase/`)
- `tests/test_stitch_ui_app.py` — 100%-offline Stitch Bio-Telemetry Native Desktop App + FastAPI/WS bridge

**Hardware, Sensors & Bridge**
- `tests/test_hardware_honesty_and_auto_sync.py` — Hardware honesty & auto-sync (critical!)
- `tests/test_hardware_failures.py` — Hardware disconnect/failure handling
- `tests/test_esp32s3_cp2_compatibility.py` — ESP32-S3 `$CP2`/`$CP3` packet compatibility
- `tests/test_wearable_auto_calibration.py` — Raw auto-calibration
- `tests/test_sensor_manager.py` — Modular sensor manager
- `tests/test_sensor_quality.py` — Signal quality control
- `tests/test_prototype_lab.py` — Prototype lab widget
- `tests/test_bridge.py` — Local LAN bridge server
- `cloud_sync_server/test_cloud_sync.py` — Isolated Cloud Sync & Server-Compute auth, Z-score calculation, doctor remote view & patient isolation

**Database, Security, Interop & Care**
- `tests/test_database.py` — SQLite schemas & CRUD
- `tests/test_security.py` — Auth, encryption, RBAC, audit logs
- `tests/test_fhir_exporter.py` — HL7 FHIR R4 export
- `tests/test_i18n_translator.py` — i18n & population benchmarks
- `tests/test_care_discovery.py` — Care & supply discovery

**Stitch primary UI (the shipped surface)**
- `tests/test_stitch_ui_app.py` — static UI wiring, `/api/wearable/ports` (`ble_default`), BLE scan/connect contract `{ok, mode, state}`
- `tests/test_stitch_ai_engines.py` — `/api/ai/features`, `/api/ai/assessment`, `/api/profile` whitelist+clamp, `/api/ai/research`, healing trend, branch schema switch
- `tests/test_secure_login.py` — anonymous API 401, HttpOnly+SameSite cookie, 5-try lockout, AES-GCM account file + `0600` key, patient→doctor 403, session revocation on second login/logout/password change, identity from session only, `4401` websocket, TLS SAN cert
- `tests/conftest.py` — sets `ENDO_TWIN_AUTH=off` so the other suites test the workstation, not the gate
- `tests/test_architecture_boundaries.py` — Stitch must not import frozen Qt apps; `.ignore` blacklist and `legacy/README.md` must stay complete

---

## 2. Common Launch & Training Commands

✅ `make bootstrap` → install · `make test` → full suite (`tests/`)
⚠️ Each file runs in its own process: Qt state leaks between modules, and any module importing
PySide6 can segfault at *interpreter shutdown* after its tests already passed. `scripts/run_tests.py`
reports that as PASS with a `[teardown crash, tests passed]` note — check the summary line, not the exit code.

```bash
# Control Center / Main Launcher
./START.sh                     # or ./ENDO_TWIN.sh

# One-command paths (see QUICKSTART.md / Makefile)
make run                       # patient workstation + login gate
make doctor                    # clinician workstation (role-gated)
make run-tls                   # HTTPS with generated self-signed cert
make test-fast                 # login + AI engines + UI + boundaries

# Individual Desktop Workstations
./LAUNCH/STITCH_APP.sh         # Exact Stitch Bio-Telemetry Patient Native App (100% offline + Cloud Sync)
./LAUNCH/STITCH_APP_DEMO.sh    # Stitch Patient App with labeled Demo Simulation stream
./LAUNCH/STITCH_DOCTOR.sh      # Exact Stitch Doctor Clinical Workstation (100% offline + Cloud Sync)
./LAUNCH/STITCH_DOCTOR_DEMO.sh # Stitch Doctor Workstation with labeled Demo Simulation stream
./LAUNCH/PATIENT_APP.sh
./LAUNCH/PATIENT_APP_DEMO.sh
./LAUNCH/DOCTOR_PC.sh          # Choose 'Open Cloud Remote' for zero-USB remote patient view
./LAUNCH/UNIFIED_WORKSTATION.sh
./LAUNCH/MODEL_TRAINER.sh
./LAUNCH/WEBSITE.sh
./LAUNCH/SHOWCASE.sh           # Runs showcase/server.py with Gemini /api/chat proxy

# Cloud Sync Server & Standalone PC Portal
python3 cloud_sync_server/app.py --port 8787
.venv/bin/python3 cloud_sync_server/pc_cloud_portal.py

# Flash ESP32-S3 BLE Wearable (50 Hz PPG DSP / 25 Hz zero-backlog BLE + fast DS18B20)
arduino-cli compile --fqbn esp32:esp32:esp32s3:FlashSize=4M,PSRAM=disabled hardware/esp32s3/endo_twin_wearable_ble
arduino-cli upload -p /dev/ttyACM0 --fqbn esp32:esp32:esp32s3:FlashSize=4M,PSRAM=disabled hardware/esp32s3/endo_twin_wearable_ble

# Build Android V10.0 Patient APK
cd android/patient && ./gradlew assembleDebug --no-daemon

# V12.0 Model Training, Honest Evaluation, C-VoI Triage & NHANES Screening
.venv/bin/python src/train_models.py
.venv/bin/python src/evaluation/honest_eval.py
.venv/bin/python src/research_dynamics/conformal_voi_triage.py
.venv/bin/python -m src.research_dynamics.criterion_ablation   # ~4 min, writes models/trained/criterion_ablation.json
.venv/bin/python src/disease_modules/nhanes_metabolic_screener.py
.venv/bin/python src/train_multi_disease.py
.venv/bin/python src/disease_branches/train_branch_models.py
.venv/bin/python src/predict_pcos.py

# Demo & Diagnostics
.venv/bin/python run_demo.py
./scripts/v9_ready_check.sh
./scripts/diagnostics.sh
./scripts/validate-all.sh
```

---

## 3. Key Utility Scripts (`scripts/`)

- **Validation & Diagnostics**: `scripts/validate_sensors.py`, `scripts/v9_ready_check.sh`, `scripts/diagnostics.sh`, `scripts/validate-all.sh`
- **Data & Metrics**: `scripts/dataset_links.py`, `scripts/generate_synthetic_dataset.py`, `scripts/generate_chatbot_qa_dataset.py` (10k chatbot Q&A training dataset -> `data/chatbot_qa/`), `scripts/train_website_chatbot.py` (trains TF-IDF+LogReg intent model -> `models/trained/chatbot_intent_model.joblib` & `showcase/chatbot_model.js`), `scripts/import_public_study.py`, `scripts/update_metrics_docs.py`
- **Docs / Exhibition / Packaging**: `scripts/sync_v10_docs_and_audit.py` (idempotent V10.0 sync across all 217 project `.md` docs), `scripts/generate_v10_presentation.py` (V10.0 20-slide PPTX + animated HTML deck), `scripts/v10_deck_assets.py`, `scripts/verify_v10_presentation.py` (20-slide visual & overflow auditor), `scripts/build_cbse_investigatory_project_book.py`, `scripts/generate_cbse_docx.py`, `scripts/generate_cbse_student_project_report.py`, `scripts/build_html_deck.py`, `scripts/generate_presentation.py`, `scripts/build_gamma_ppt_zip.py`, `scripts/build_pcb_master_book_pdf_and_txt.py`, `scripts/create_gerber_zip.py`, `scripts/build_chatbot_zip.py`, `scripts/create_compact_assessment_zip.py`

## Extensions (opt-in)
```bash
.venv/bin/python -m pytest -q extensions/tests   # isolated suite, run on request only
ENDO_EXT=1 ./START.sh                            # enable extensions
```
- tests: extensions/tests/test_ui_panel.py; android/patient/app/src/test/.../extensions/ExtensionsTest.kt (./gradlew testDebugUnitTest)
