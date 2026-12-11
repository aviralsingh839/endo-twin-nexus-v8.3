# ENDO-TWIN NEXUS — AI Brain Index (READ THIS FIRST)

> **MANDATORY QUOTA-SAVING RULE**:
> **NEVER** run repo-wide `find`, `glob`, `list_dir`, or `grep` across the root workspace before consulting this `brain/` folder.
> This folder is the **complete, verified map** of the codebase. Use it **in place of scanning** to jump straight to the exact file and symbol you need.

---

## 1. Project Identity Card

| Field | Value |
| :--- | :--- |
| **Name** | ENDO-TWIN NEXUS — Multimodal AI Digital Hormone Twin (V8.3 → V10.0 → V11.0 Final Engineering Hybrid) |
| **Disclaimer** | Research / risk-screening prototype. **NOT** a medical device. Never claim clinical diagnosis. |
| **Primary Stack** | Python 3 (`.venv`), FastAPI + WebSocket, HTML/Tailwind/JS (`desktop/stitch_ui` — **primary UI**), PySide6 (`6.12.0`, legacy Qt shells), scikit-learn, numpy, pandas, scipy, SQLite |
| **Secondary Stacks** | Kotlin / Jetpack Compose (Android), HTML/CSS/JS (`website/`), C++/Arduino (`hardware/`) |
| **Test Runner** | `pytest` (`pytest.ini`: `testpaths = tests`, `pythonpath = . src`) |
| **Total Repo Size** | ~3,500+ files — **only ~200 files are active source code**; the rest are Android build artifacts, docs, datasets, and exports. |

---

## 0. Graphify Code Graph (USE BEFORE grep/Read)

A code-only knowledge graph of `src/ desktop/ database/ core/` lives in `graphify-out/graph.json` (gitignored; 169 files, 3,876 nodes). Prefer these tiny `file:line` lookups over reading files:

| Need | Command |
| :--- | :--- |
| Where is X defined | `graphify def X` |
| Who calls X / what X calls | `graphify callers X` / `graphify callees X` (`--depth 3` for blast radius) |
| Path from A to B | `graphify chain A B` |
| Who imports a file | `graphify importers path/to/file.py` |
| Tests covering X | `graphify tests X` |
| Symbols in a big file (instead of reading it) | `graphify outline desktop/patient_app/main.py` |
| Broad "how does feature span files" | `graphify query "<question>"` |

Rebuild after big code changes: `/graphify src --update` (AST only, zero LLM tokens). Never run graphify on docs/notebooklm/data (expensive semantic extraction).

---

## 2. Task-to-Brain Routing Table

Read **ONLY** the brain file(s) matching your current task:

| If your task involves... | Read this Brain file |
| :--- | :--- |
| Understanding repo layout, active vs legacy dirs, core data models | [`brain/ARCHITECTURE.md`](ARCHITECTURE.md) |
| **Which UI is live vs legacy, Stitch AI endpoints** | [`brain/UI_DESKTOP.md`](UI_DESKTOP.md) |
| AI/ML models, 5 disease branches, training, evaluation, XAI, Neural ODE, ultrasound CV | [`brain/ML_AND_DISEASE.md`](ML_AND_DISEASE.md) |
| Desktop UI (Patient App, Doctor App, Unified Workstation, Model Trainer, Design System) | [`brain/UI_DESKTOP.md`](UI_DESKTOP.md) |
| SQLite DBs, Personal Twin, self-learning baselines, security/isolation, FHIR, PDF/OCR reports | [`brain/DATABASE_AND_TWIN.md`](DATABASE_AND_TWIN.md) |
| ESP32-S3 / Arduino / ESP8266 firmware, PCB, serial/BLE/TCP readers, signal processing | [`brain/HARDWARE_AND_IO.md`](HARDWARE_AND_IO.md) |
| Android apps (Kotlin) or Patient Web Portal (`website/`) | [`brain/MOBILE_AND_WEB.md`](MOBILE_AND_WEB.md) |
| Running tests, CLI commands, launchers, utility scripts | [`brain/TESTING_AND_COMMANDS.md`](TESTING_AND_COMMANDS.md) |
| Clinical honesty rules, patient isolation invariants, coding & brain maintenance rules | [`brain/CONVENTIONS_AND_RULES.md`](CONVENTIONS_AND_RULES.md) |

---

## 3. DO NOT SCAN Blacklist (Saves ~90% Quota)

> **Enforced in code**: `.ignore` at the repo root makes `rg`/grep/glob skip the whole table below, so
> they are unreachable without `rg -u`. Two generated blobs are in there too:
> `ENDO_TWIN_NEXUS_V10_Presentation.html` (544k tokens) and `desktop/stitch_ui/static/tailwind.js` (113k).
> Add a new heavy dir to `.ignore`, not just to this table.

**NEVER** recursively list, search, or read inside these directories unless the user explicitly asks about them:

| Directory | File Count | Why to Skip |
| :--- | :---: | :--- |
| `android/` | 2,047 | Gradle caches, KSP generated files, build outputs — use [`brain/MOBILE_AND_WEB.md`](MOBILE_AND_WEB.md) for the ~15 real `.kt` files |
| `data/` | 305 | Raw/processed CSV datasets and runtime data |
| `docs/` | 272 | Exhibition reports, PDFs, long markdown docs — **still referenced by `scripts/build_*`**, do not move |
| `legacy/notebooklm_exports/` | 214 | Exported NotebookLM copies of docs + images (moved to `legacy/`) |
| `chrono_pcos_project V8/` | 206 | Legacy V8 snapshot (archived) |
| `exports/` | 144 | Generated PDFs, charts, zips, deliverables |
| `catboost_info/`, `dist/`, `DIST/`, `.venv/`, `.pytest_cache/` | — | Build/training/runtime artifacts |

---

## 4. Fast Execution Workflow (3 Steps)

1. **Route**: Check the table above → open 1–2 relevant `brain/*.md` files.
2. **Pinpoint**: Get the exact file path and class/function name from the brain file.
3. **Targeted Read**: Use `grep_search` on **that specific file** (especially for large UI files like `desktop/patient_app/main.py`) and read only the needed line range with `view_file`.

---

## 5. Keep the Brain Alive

Whenever you **add, move, rename, or delete** a source file, major class/function, CLI command, or test file, update the corresponding `brain/*.md` file before finishing your task.
