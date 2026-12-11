# Docs index — read these, skip the rest

The repository accumulated 97 top-level doc files and 214 Notion/NotebookLM exports.
This page is the map: four canonical documents, everything else is historical.

## Canonical (kept current)

| Doc | Covers |
|---|---|
| [`QUICKSTART.md`](../QUICKSTART.md) | install, run, login, test — start here |
| [`V11_TECHNICAL_REFERENCE.md`](V11_TECHNICAL_REFERENCE.md) | architecture, ML rigor, CLI surface |
| [`PREREGISTRATION_CRITERION_ABLATION.md`](PREREGISTRATION_CRITERION_ABLATION.md) | pre-registered Tier A criterion-ablation protocol, decision rule, kill list |
| [`../brain/INDEX.md`](../brain/INDEX.md) | task → exact file/class router (agent + human) |
| [`../legacy/README.md`](../legacy/README.md) | what is frozen (Qt workstations, exports) and why |

## Exhibition material (CBSE 2026–2027)

`cbse_exhibition_2026_2027/` — synopsis, project report, paper, deck script, rubric guide.
Regenerate with `scripts/build_cbse_investigatory_project_book.py`.

## Historical (do not update)

- `legacy/notebooklm_exports/` — 214 AI-generated summaries of earlier versions
- `*_V8_*`, `*_V10_*`, `*_V11_*` build artifacts and one-off reports
- `exports/`, `reports/` — generated output, safe to delete and rebuild

Rule of thumb: if a document describes the Stitch UI or the login gate, it must match
`desktop/stitch_ui/`. If it describes the Qt workstations, it belongs in `legacy/`.
