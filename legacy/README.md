# Legacy vs Active — where the old code lives

The product surface is **Stitch** (`desktop/stitch_ui`): FastAPI + WebSocket backend with a
browser UI, launched by `LAUNCH/STITCH_APP.sh` / `LAUNCH/STITCH_DOCTOR.sh` and from the
Control Center (`launcher/main.py`, cards "Patient/Doctor Workstation — Stitch").

Everything below still exists and still imports, but is **feature-frozen**: no new work goes
in here. It is listed so nobody re-discovers it and mistakes it for the product.

## Legacy code (still imported by tests — do not move without updating them)

| Path | What it is | Referenced by |
|---|---|---|
| `desktop/patient_app/` | Old PySide6 patient workstation (8,468-line `main.py`) | 24 files incl. `tests/test_hardware_honesty_and_auto_sync.py` |
| `desktop/doctor_app/` | Old PySide6 doctor workstation | 22 files |
| `desktop/unified_workstation.py`, `desktop/model_trainer_app.py` | Older Qt shells | launcher scripts |
| `src/ui/` | V8.3 Qt UI (`MainWindow`, themes) | 14 files |
| `apps/`, `demo/` | V8 entry points and science-fair demo runners | `tests/test_endo_twin_isolation.py`, `run_demo.py` |
| `chrono_pcos_project V8/` | Archived V8 snapshot (do not scan) | — |

## Legacy docs (archived, not maintained)

| Path | Status |
|---|---|
| `docs/` | Exhibition/report material, 270 files — superseded by `brain/` |
| `notebooklm_all_docs/` | Flat exports of `docs/`, 214 files |
| `exports/` | Generated PDFs, charts, zips |
| root `00_*.md`, `GSD-STYLE.md` | Earlier AI onboarding notes; `brain/` is authoritative |

`brain/` is the maintained documentation set. If a legacy doc disagrees with `brain/`, `brain/` wins.

## Why the code was not physically moved

`desktop/patient_app`, `desktop/doctor_app`, `src/ui` and `apps/` are still imported by the
test suite and by launcher status checks. Moving them requires a shim layer or a test rewrite;
that is a separate, test-heavy change. Until then, separation is enforced by:

1. `brain/UI_DESKTOP.md` §1B marking them feature-frozen.
2. `.ignore` keeping `android/`, `data/`, `docs/`, `exports/`, `legacy/notebooklm_exports/`,
   `chrono_pcos_project V8/` and the two giant generated blobs out of every search.
3. `tests/test_architecture_boundaries.py` — fails if Stitch ever imports a frozen Qt app,
   or if this manifest / the blacklist loses an entry. The boundary is mechanised, not a promise.
4. This manifest.

### What did move

`notebooklm_all_docs/` → `legacy/notebooklm_exports/` (214 redundant exports, no code reads them).

### What blocked the rest

| Candidate | Why it stays | Unblock |
|---|---|---|
| `docs/` | 8 scripts hardcode `ROOT / "docs"` (`build_cbse_*`, `build_pcb_master_book`, `update_metrics_docs`, `validate_sensors`, …) | Move + patch all 8 paths in one commit |
| `desktop/patient_app/`, `desktop/doctor_app/` | 24 and 22 files import them; `tests/test_hardware_honesty_and_auto_sync.py` imports `PatientWindow` | Move + add `desktop/<name>/main.py` re-export shims, then migrate tests |
| `src/ui/`, `apps/` | 14 and 7 importers incl. `tests/test_endo_twin_isolation.py` | Same shim strategy |

