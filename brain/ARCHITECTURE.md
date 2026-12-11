# System Architecture & Repository Map

> Consult this file instead of listing or scanning directories.

---

## 1. End-to-End Data Flow

```text
[Wearable Hardware: ESP32-S3 / Mega Lab / ESP8266]
        │  $CP3 CRC Telemetry (USB Serial / Wi-Fi TCP / BLE GATT)
        ▼
[src/serial_io/]  (arduino_reader, network_reader, ble_reader, packet_parser)
        │  SensorSample
        ▼
[src/signal_processing/]  (ppg, analog_ppg, ecg, gsr, hrv, imu, spo2, temperature, environment)
        │  Cleaned physiological metrics
        ▼
[src/core/]  (raw_calibration, quality_control, feature_extraction, shared_features)
        │  FeatureVector / SharedPhysiologicalFeatures
        ├─────────────────────────────────────────────┐
        ▼                                             ▼
[database/ & src/utils/history_store.py]    [src/personal_twin/ & src/core/personal_baseline.py]
 (Local SQLite, Patient Isolation, Auth)     (Welford Online Mean/Std, Bayesian Calibration)
        │                                             │
        └──────────────────────┬──────────────────────┘
                               ▼
[src/disease_branches/ & src/disease_modules/ & src/fusion/]
 (5 Disease Branches: PCOS, Endometriosis, Diabetes, POTS, Thyroid + XAI + Neural ODE + Conformal)
                               │
                               ▼
[desktop/ (PySide6) | android/ (Kotlin) | website/ (Web Portal) | reports/ & FHIR]
```

---

## 2. Top-Level Directory Map (Active vs Legacy)

### Active Core Code
| Directory | Purpose | Status |
| :--- | :--- | :--- |
| `src/` | Primary Python engine: config, data models, signal processing, serial I/O, core baselines, 5 disease branches, disease modules, AI training/evaluation, personal twin, utilities | **ACTIVE** |
| `desktop/` | Modern PySide6 desktop workstations (Patient App, Doctor App, Unified Workstation, Model Trainer, Design System) | **ACTIVE** |
| `database/` | Local-first SQLite schema (`LocalDatabase`, `EndoTwinDatabase`) + `security.py` (Auth, Encryption, Audit) | **ACTIVE** |
| `core/` | High-level wrappers + active `i18n/translator.py`, `interoperability/fhir_exporter.py`, `sensors/sensor_manager.py`, `chrono_metabolic/` | **ACTIVE** |
| `endo_twin/` | Top-level ENDO-TWIN research framework (baseline, identity, interfaces, longitudinal, models, physiology, provenance, registry, uncertainty) | **ACTIVE** |
| `disease_models/` | `chrono_pcos/` disease-model plugin adapter (`ChronoPCOSDiseaseModel`, `RealPCOSModelAdapter`) | **ACTIVE** |
| `services/` | Local LAN phone/workstation bridge (`services/bridge/server.py`) | **ACTIVE** |
| `cloud_sync_server/` | Isolated zero-dependency Cloud Sync & Server-Compute backend (`app.py`, `client_sdk.py`, `pc_cloud_portal.py`, `doctor_cloud_widget.py`, `render.yaml`, `test_cloud_sync.py`; deployed on Render) | **ACTIVE** |
| `provider_network/` | Care & supply discovery (`provider_network/care_discovery.py`) | **ACTIVE** |
| `reports/` | Report generation (`reports/report_generator.py`) | **ACTIVE** |
| `hardware/` | ESP32-S3 (Wi-Fi `$CP3` & 40 Hz BLE GATT), Arduino Mega, ESP8266 firmware + PCB Gerbers/BOM/Schematics (`hardware/legacy/` is archived) | **ACTIVE** |
| `website/` | Static Patient Web Portal (`index.html`, `script.js`, `style.css`) | **ACTIVE** |
| `showcase/` | Interactive Lavender & Pastel Project Showcase Website with Gemini API proxy (`server.py`, Vercel `api/chat.js`) & offline ML fallback (`chatbot_model.js`) | **ACTIVE** |
| `android/` | Kotlin/Compose V10.0 Patient (BLE GATT, 5 branches, Gemini chat, Cloud Sync) & Doctor mobile apps | **ACTIVE** |
| `models/` | Trained `.joblib` ensembles, manifests, and calibration plots | **ACTIVE** |
| `tests/` | 39+ pytest test suites covering all engines, UI, hardware honesty, security, isolation, showcase & cloud sync | **ACTIVE** |
| `launcher/` & `LAUNCH/` | Engineering Control Center (`launcher/main.py`) and one-click `.sh` launch scripts | **ACTIVE** |
| `scripts/` | Build, dataset, PDF/DOCX/HTML deck generation, and validation scripts | **ACTIVE** |

### Legacy / Reference / Do-Not-Scan
| Directory | Purpose |
| :--- | :--- |
| `src/ui/` & `apps/main/` | Earlier V8.3 PySide6 UI (`MainWindow`, `EndoTwinMainApp`) — superseded by `desktop/` for V9+ |
| `demo/` | Science-fair 16/17-step demo runners (`demo_flow.py`, `full_showcase.py`) |
| `chrono_pcos_project V8/` | Archived V8 snapshot (**do not edit/scan**) |
| `docs/`, `exports/`, `data/` | Documentation, datasets, exported reports (**do not scan**) |
| `legacy/` | Migration boundary: `legacy/README.md` = active-vs-frozen manifest, `legacy/notebooklm_exports/` = archived doc exports |

---

## 3. Core Data Models & Configuration

| File | Key Symbols | Role |
| :--- | :--- | :--- |
| `src/config.py` (149L) | `UserProfile` | Global paths, thresholds, and user profile config |
| `src/data_models.py` (368L) | `SensorQuality`, `SensorSample`, `FeatureVector`, `SharedPhysiologicalFeatures`, `HormoneEstimate`, `RiskResult` | Canonical typed dataclasses passed across the entire pipeline |
| `src/endo_twin/core/measurement.py` (301L) | `ProvenanceLabel`, `MeasurementType`, `SensorReading`, `Measurement`, `Feature`, `Observation` | Disease-agnostic measurement & provenance types |
| `src/endo_twin/core/patient.py` (154L) | `Patient`, `PatientIdentity` | Disease-agnostic patient identity model |
| `src/endo_twin/core/twin_core.py` (257L) | `EndoTwinConfig`, `EndoTwinCore` | General platform orchestrator (no disease-specific assumptions) |
| `src/endo_twin/models/disease_model_interface.py` (233L) | `DiseaseModelCategory`, `DiseaseModelManifest`, `DiseaseModelResult`, `DiseaseModel` | Abstract plugin contract for all disease models |
| `src/endo_twin/models/model_registry.py` (249L) | `GeneralModelInfo`, `ModelRegistry`, `get_global_registry` | Global model registration & lookup |
| `endo_twin/core/twin.py` (130L) | `TwinConfig`, `EndoTwinCore` | Top-level research framework orchestrator (mirrors `src/endo_twin/`) |

> **Important Dual-Namespace Note**: Both `endo_twin/` (top-level) and `src/endo_twin/` exist because `pytest.ini` sets `pythonpath = . src`. Always check imports in the calling file before editing either one.

---

## Hub Classes (God Nodes, from graphify)

Most-connected classes — changes here have the widest blast radius. Check `graphify callers <Name>` before editing.

| Class | Edges | Role |
| :--- | :---: | :--- |
| `PatientWindow` | 158 | Patient desktop app shell (`desktop/patient_app/main.py`) — over-coupled, refactor target |
| `DoctorWindow` | 87 | Doctor app shell (`desktop/doctor_app/main_enhanced.py`) |
| `HistoryStore` | 77 | Measurement history persistence (`src/utils/history_store.py`) |
| `MainWindow` | 67 | Legacy/alt main window |
| `SharedPhysiologicalFeatures` | 52 | Shared feature contract between DSP and disease engines |
| `LocalDatabase` | 47 | SQLite layer (`database/`) |
| `UnifiedWorkstation` | 47 | `desktop/unified_workstation.py` |
| `ModelTrainingWidget` | 45 | `desktop/model_trainer_widget.py` |
| `PersonalAdaptiveModel` | 44 | Personal twin adaptive model |
| `PCOSAIPredictor` | 40 | `src/disease_modules/pcos_ai_inference.py` |

Known coupling smell: `PatientWindow` uses `FHIRExporter` directly (UI → interop, no service layer).

---

## `extensions/` (Opt-in, isolated — `ENDO_EXT=1`)

Nothing in existing code imports it. Tests: `pytest extensions/tests` (not in `pytest.ini`).

| File | Key symbols |
| :--- | :--- |
| `extensions/__init__.py` | `enabled()` (env flag) |
| `extensions/core/contract.py` | `ExtensionOutput`, `Provenance`, `assert_safe_wording`, `FORBIDDEN_PHRASES` |
| `extensions/core/baselines.py` | `EWWelford(alpha)`, `FrozenBaseline.from_values/from_ew` |
| `extensions/core/conformal.py` | `MondrianConformal` (LAC, per `ambient_band/skin_tone/bmi_band`, `<min_n`→abstain), `is_abstain` |
| `extensions/core/quality_gate.py` | `QualityGate.flags/forces_abstain` |
| `extensions/core/event_store.py` | `EventStore` (SQLite + Fernet payloads + SHA-256 hash chain, idempotent `event_id`, `verify_chain`) |
| `extensions/core/fhir_adapter.py` | `to_fhir_observation` (wraps existing `FHIRExporter`; abstain → `IND`) |
| `extensions/nexttest_voi/voi.py` | `prior_from_set`, `evoi`, `rank`, `recommend`, `simulate_cost`, `load_prices` (template: `nexttest_voi/lab_prices.template.json`, nulls rejected) |
| `extensions/therapytwin/tracker.py` | bocpd_recent_change (NIG Student-t, hazard 1/60), fit_response (exp, tau grid), assess -> responding/not_responding/insufficient_data |
| `extensions/thermograd/thermal.py` | compensate (within-night ridge skin~ambient, DS18B20/BMP280/MPU6050), shift_logbf (m=8..18, d0=0.3, s=0.15), assess -> abstain if ambient>33C |
| `extensions/asahahub/{triage,sync}.py` | triage (8 red flags -> REFER; conformal {routine,monitor,refer}: refer/abstain -> REFER, {routine,monitor} -> MONITOR), SyncQueue (SHA-256 chained SQLite, UUID idempotent), SyncReceiver |
| `extensions/mealchallenge_ir/{features,benchmark}.py` | RESEARCH ONLY: window_features (QualityGate rejects motion/poor contact), meal_features (10-min baseline + 24x5-min post-meal, normalized, rejected=NaN), benchmark (TyG+BMI+waist+age baseline FIRST, then delta-AUC, GroupKFold participant-level CV w/ leakage assert) |

Planned modules (one per cycle): `nexttest_voi` → `therapytwin` → `thermograd` → `asahahub` → `mealchallenge_ir`. UI: PatientWindow first, then DoctorWindow; never UnifiedWorkstation.
