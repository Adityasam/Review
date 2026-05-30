from __future__ import annotations

from pathlib import Path

from review_app.app.utils.qr import generate_qr_png


def test_generate_qr_png_creates_file(tmp_path: Path):
    filename = generate_qr_png(str(tmp_path), "demo.png", "https://example.com/r/demo")
    path = tmp_path / "qrcodes" / filename
    assert path.exists()
    assert path.stat().st_size > 0
