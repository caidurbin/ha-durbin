"""The card preview page builds, and holds the cards and its made-up data."""

import runpy
import sys
from pathlib import Path


def test_preview_page_builds(tmp_path: Path, monkeypatch) -> None:
    out = tmp_path / "preview.html"
    monkeypatch.setattr(sys, "argv", ["preview_cards.py", str(out)])
    runpy.run_path(
        str(Path(__file__).parent.parent / "dev" / "preview_cards.py"),
        run_name="__main__",
    )
    html = out.read_text()
    assert 'const MUSIC_CARD = "durbin-music-shortcuts-card"' in html
    assert 'const CONTROLS_CARD = "durbin-music-controls-card"' in html
    assert 'const TV_CARD = "durbin-tv-room-card"' in html
    assert "customElements.define(type, element)" in html
    assert "Morning Coffee" in html
    assert "/durbin/music_shortcuts/art" not in html
