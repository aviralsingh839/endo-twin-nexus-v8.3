"""The patient web portal must stay a static, honest, hardware-free page."""
from pathlib import Path

ROOT = Path(__file__).parents[1]
HTML = ROOT / "website" / "index.html"
JS = ROOT / "website" / "script.js"


def test_website_portal_assets():
    source = HTML.read_text(encoding="utf-8")
    script = JS.read_text(encoding="utf-8") if JS.is_file() else ""

    assert "<!doctype html>" in source.lower()
    assert "<style>" in source or 'rel="stylesheet"' in source
    assert "<script" in source

    # static page: no live telemetry calls, no client-side persistence of patient data
    for pattern in ("fetch(", "new WebSocket", "XMLHttpRequest"):
        assert pattern not in source and pattern not in script, pattern
    assert "localStorage" not in source and "localStorage" not in script

    # honesty: a research prototype needs its disclaimer on the page
    lowered = source.lower()
    assert "not a medical device" in lowered
    assert "research prototype" in lowered
    assert "disease-branches" in source


if __name__ == "__main__":
    test_website_portal_assets()
