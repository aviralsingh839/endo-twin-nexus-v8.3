# Desktop UI, Workstations & Design System

> **CRITICAL TOKEN-SAVING WARNING**:
> `desktop/patient_app/main.py` (7,701L), `desktop/patient_app/disease_branch_views.py` (4,419L), `desktop/doctor_app/main_enhanced.py` (2,275L), and `desktop/model_trainer_widget.py` (2,136L) are **large files**.
> **NEVER read them in full.** Always `grep_search` inside the specific file for the class/method/tab name, then `view_file` only the relevant line range.

---

## 1. Active Desktop Applications (`desktop/`)

> **PRIMARY UI = Stitch** (`desktop/stitch_ui`, browser-based FastAPI + HTML/JS). The PySide6
> workstations further down are legacy-but-importable (tests still import `PatientWindow` /
> `DoctorWindow`); new feature work goes into `stitch_ui`, never into the Qt shells.

### 1A. Stitch (primary, browser UI)

| File | Lines | Key symbols |
| :--- | :---: | :--- |
| `desktop/stitch_ui/app.py` | 159 | `StitchDesktopWindow`, `main()`, `--role patient\|doctor\|self-learning`, LAN bind `0.0.0.0` |
| `desktop/stitch_ui/backend.py` | 1,330 | `NexusTelemetryHub`, `create_app`, 33 routes, `/ws/telemetry` @6.6 Hz |
| `desktop/stitch_ui/ai_engines.py` | 250 | `FIELD_SCHEMA`, `coerce_fields`, `run_assessment` (real branch engines) |
| `desktop/stitch_ui/security.py` | 300 | `AuthStore` (scrypt + AES-GCM account file), `SessionManager`, `ensure_self_signed_cert` |
| `desktop/stitch_ui/static/index.html` | 1,690 | 12 tab panels incl. `tab-ai-engines`, `switchTab()` |
| `desktop/stitch_ui/static/nexus_bridge.js` | 800 | `applyState`, `mountPatientLoginGate`, `mountAiEnginesPanel`, `renderAiHealthRisk` |
| `desktop/stitch_ui/static/self_learning_bridge.js` | 470 | `applyLiveStats` (cohort/hardware tiles from `/api/self_learning/profiles`), `initProfilesPage`, `initCalibratePage` |

**No invented telemetry (2026-12):** the self-learning and doctor screens used to print hardcoded `250 S/s`, `5/5 nodes`, `18 subjects`, `SQLITE-AES`, `SRAM Heap: 284 KB`, `36.42 °C` and a `Math.random()` packet terminal. All of it is gone. Values now come from `/api/state` (`hardware`, `packet_log`, `sample_rate_hz`) and the `stats` block of `/api/self_learning/profiles`. Disconnected reads `DEVICE NOT CONNECTED`, `0 / 0`, `OFFLINE`. The store is plaintext JSON — the UI says so; only the account file is AES-GCM. If you add a tile, wire it to an endpoint or show an empty state.

**Login gate** (on by default; `--no-auth` / `ENDO_TWIN_AUTH=off` disables):

| Route | Purpose |
| :--- | :--- |
| `POST /api/auth/register` | Creates the account; requires `consent: true`; invite required once any account exists or when the client is not loopback |
| `POST /api/auth/login` | scrypt verify, 5-failure lockout, starts a server-side session, binds the hub to that patient |
| `POST /api/auth/logout` \| `POST /api/auth/password` | Revoke session / rotate password and kill all sessions |
| `POST /api/auth/delete_account` | Password-verified erasure: account + participant rows in all 5 branch stores (PRIVACY.md) |
| `GET /api/auth/me` | Session probe used by the gate (returns `authenticated: false` when absent) |
| `POST /api/patient/local_login` | Retired → `410`; identity can no longer be claimed by the client |

Middleware: every `/api/*` except the three auth routes needs a session; `/api/doctor/*` and `/doctor`
need `role == "doctor"`; `/ws/telemetry` closes with `4401` when unauthenticated. Sessions are
single-identity per process (`sessions.revoke_all()` on login), which is what makes the shared
`hub.participant_id` safe.


**Stitch AI endpoints** (real engines, zero fabricated numbers):

| Route | Purpose |
| :--- | :--- |
| `GET /api/ai/features` | Schema + current values of fields the active branch engine reads |
| `GET /api/ai/assessment?force=0` | Runs the real engine → probability, risk tier, `conformal_verdict`, metrics, `missing_inputs`, `basis`, disclaimer |
| `POST /api/profile` | Whitelists + clamps fields to `FIELD_SCHEMA`, saves to `GLOBAL_BRANCH_STORE`, re-runs engine |
| `GET /api/ai/research` | HPO-axis ODE, C-VoI artifact headline, symptom-log pain trend, Welford baseline |
| `POST /api/wearable/connect` | `{ok, mode, state}`; `state.hardware.port` = `BLE:AA:BB:..`, `/dev/ttyACM0`, `host:port`, `DEMO` |

### 1B. Legacy Qt workstations (importable, feature-frozen)

| App | Entry File | Lines | Key Classes / Functions | Launch Script |
| :--- | :--- | :---: | :--- | :--- |
| **Patient Workstation** | `desktop/patient_app/main.py` | 8,465 | `SmartStackedWidget`, `PatientWindow` (top-bar `📡 Connect BLE` + inline Wearable Device BLE GATT scan/connect), `run()` | `LAUNCH/PATIENT_APP.sh` (`--ble`, `--ble-device`) / `LAUNCH/PATIENT_APP_DEMO.sh` |
| **Doctor Workstation** | `desktop/doctor_app/main_enhanced.py` | 2,289 | `DoctorWindow` (includes `Cloud Patients` remote tab via `cloud_sync_server/doctor_cloud_widget.py` & BLE reconnect), `run()` | `LAUNCH/DOCTOR_PC.sh` |
| **Unified Workstation** | `desktop/unified_workstation.py` | 617 | `LiveConfig`, `StartupDialog`, `Session`, `AddPatientDialog`, `UnifiedWorkstation`, `main()` | `LAUNCH/UNIFIED_WORKSTATION.sh` |
| **Model Trainer Studio** | `desktop/model_trainer_app.py` | 61 | `ModelTrainerAppWindow`, `main()` | `LAUNCH/MODEL_TRAINER.sh` |
| **Self-Learning Twin App** | `src/personal_twin/self_learning_app.py` | 472 | `SelfLearningWindow`, `main()` | — |
| **Stitch Bio-Telemetry App** | `desktop/stitch_ui/app.py` | 120 | `StitchDesktopWindow`, `main()`, FastAPI+WS bridge (`desktop/stitch_ui/backend.py`, incl. `/api/wearable/ble/scan` & `mode="ble"`), 100%-offline `static/` | `LAUNCH/STITCH_APP.sh` / `LAUNCH/STITCH_APP_DEMO.sh` |
| **Control Center Launcher** | `launcher/main.py` | 569 | `get_status`, `get_launcher_status`, `main()` | `START.sh` / `ENDO_TWIN.sh` |

---

## 2. Patient App Sub-Modules (`desktop/patient_app/`)

| File | Lines | Key Classes | Purpose |
| :--- | :---: | :--- | :--- |
| `desktop/patient_app/disease_branch_views.py` | 4,419 | `PCOSBranchView`, `EndometriosisBranchView`, `DiabetesBranchView`, `POTSBranchView`, `ThyroidBranchView`, `create_branch_view()` | Dedicated UI tab views for all 5 disease branches |
| `desktop/patient_app/ai_upgrade_widgets.py` | 1,023 | `MultimodalAICard`, `SyntheticCohortCard`, `LongitudinalSurvivalCard`, `HormonalNeuralODECard`, `BayesianCalibrationCard`, `CounterfactualRecourseCard`, `LabReportOCRCard` | V9.5 interactive AI upgrade cards |

---

## 3. Doctor App Sub-Modules (`desktop/doctor_app/`)

| File | Lines | Key Classes | Purpose |
| :--- | :---: | :--- | :--- |
| `desktop/doctor_app/ten_minute_wear_diagnostic.py` | 987 | `TenMinuteMultiGraphCanvas`, `TenMinuteWearDiagnosticWidget` | 10-minute wearable diagnostic hub & multi-disease estimator |
| `desktop/doctor_app/patient_management.py` | 188 | `DoctorDashboard`, `PatientManager`, `PhysiologicalDataViewer`, `AdvancedAnalysisViewer`, `UltrasoundViewer`, `LongitudinalViewer`, `ReportGenerator` | Patient management helpers |

---

## 4. Shared Design System, Themes & Reusable Widgets (`desktop/`)

| File | Lines | Key Symbols | Purpose |
| :--- | :---: | :--- | :--- |
| `desktop/design_system.py` | 1,123 | `DisplayPreferences`, `DisplayPreferencesManager`, `HealthyRangeBarWidget`, `InfoPopoverButton`, `ConvertibleUnitInput`, `AccuracyTimingBanner`, `ComparativeTrendChart`, `MultiTrackPCODTimelineWidget`, `strip_emojis`, `load_svg_icon`, unit converters (`cm_to_ft_in`, `kg_to_lb`, etc.) | Unified clinical design system, SVG icons, unit conversion, smart widgets |
| `desktop/ui_components.py` | 1,547 | `RingProgressWidget`, `WaveSparkline`, `MetricCardWidget`, `LiveSensorGraph`, `UltrasoundViewer`, `CycleTrackerWidget`, `QuickActionButton`, `HeartbeatWaveformWidget` | High-fidelity medical dashboard widgets |
| `desktop/workstation_theme.py` | 333 | `qss_tint`, `get_app_qss`, `branch_accent_qss`, `card`, `section_header`, `pill`, `status_badge` | Shared QSS styling & per-branch accent colors |
| `desktop/workstation_runtime.py` | 729 | `ModeConfig`, `ModeDialog`, `StreamingFeatureProcessor`, `LiveSession`, `Sparkline`, `RingGauge`, `choose_mode` | Shared live sensor session, startup dialog, plotting |
| `desktop/unified_engine.py` | 94 | `disease_context`, `context_ready`, `build_shared_from_feature`, `compute_research_index` | Pure-Python logic for Unified Workstation |
| `desktop/model_trainer_widget.py` | 2,136 | `ModelTrainingEngine`, `ModelTrainingWidget` | In-app model training & accuracy evaluation UI |
| `desktop/clinical_simulator_widget.py` | 685 | `ClinicalSimulatorWidget` | Interactive clinical simulator & XAI widget |
| `desktop/prototype_lab.py` | 370 | `PrototypeLabWidget` | Hardware prototype validation lab |
| `desktop/model_lab.py` | 265 | `ReviewDialog`, `ModelLabWidget` | V8.7 research Model Lab |
| `desktop/demo_data.py` | 161 | `ConditionStr`, `DemoCase`, `get_demo_cases`, `condition_list`, `sorted_cases` | Synchronized clinical demo cases |
| `desktop/assets/generate_assets.py` | 278 | `generate_*_art`, `make_full_banner` | Medical banner artwork generator |

---

## 5. Legacy V8.3 UI (`src/ui/` & `apps/main/`)

Only touch if explicitly working on V8.3 compatibility or shared `PCOSComplicationPanel`:
- `src/ui/main_window.py` (1,570L) — `MainWindow`, `run()` (entry via `src/app.py`)
- `src/ui/pcos_complication_panel.py` (394L) — `PCOSComplicationPanel`, `PCODProgressPanel`
- `src/ui/theme.py` (335L) & `src/ui/theme_v83_premium.py` (542L) — V8.3 QSS & plot styling
- `src/ui/gauges.py`, `src/ui/live_plots.py`, `src/ui/vital_cards.py`
- `apps/main/main_app.py` (600L) — `EndoTwinMainApp`
| `extensions/ui/patient_panel.py` | Research Extensions tab, hooked in PatientWindow only when ENDO_EXT=1 |
| Doctor: `main_enhanced.py` 'Research Extensions' nav page when ENDO_EXT=1 (reuses build_panel) |
