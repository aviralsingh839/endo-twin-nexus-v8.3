"""Architecture boundary guards.

The product surface is Stitch (`desktop/stitch_ui`). These tests fail if a new change
re-couples it to the frozen Qt workstations, or if the search blacklist / legacy manifest
silently disappears.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STITCH = ROOT / "desktop" / "stitch_ui"

FROZEN = ("desktop.patient_app", "desktop.doctor_app", "src.ui", "apps.main")


def test_stitch_does_not_import_frozen_qt_apps():
    offenders = []
    for path in list(STITCH.glob("*.py")) + list(STITCH.glob("static/*.js")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        for module in FROZEN:
            if re.search(rf"(from|import)\s+{re.escape(module)}", text):
                offenders.append(f"{path.name} → {module}")
    assert offenders == [], f"Stitch must not depend on frozen Qt code: {offenders}"


def test_search_blacklist_still_covers_heavy_dirs():
    ignore = (ROOT / ".ignore").read_text(encoding="utf-8")
    for entry in ("android/", "data/", "docs/", "exports/", "graphify-out/", "legacy/notebooklm_exports/"):
        assert entry in ignore, f"{entry} missing from .ignore"


def test_legacy_manifest_lists_every_frozen_app():
    manifest = (ROOT / "legacy" / "README.md").read_text(encoding="utf-8")
    for path in ("desktop/patient_app/", "desktop/doctor_app/", "src/ui/", "chrono_pcos_project V8/"):
        assert path in manifest, f"{path} not documented in legacy/README.md"


def test_stitch_has_no_hardcoded_patient_identity_in_new_ai_tab():
    html = (STITCH / "static" / "index.html").read_text(encoding="utf-8")
    # The AI Engines panel must stay data-driven: no demo probabilities baked into markup.
    panel = html.split('id="tab-ai-engines"', 1)[1].split("</section>", 1)[0]
    assert not re.search(r"\d+\.\d+%", panel), "AI tab must not contain hardcoded percentages"
