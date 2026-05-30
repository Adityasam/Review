from __future__ import annotations

import os
from pathlib import Path

import qrcode


def ensure_qr_dir(static_folder: str) -> Path:
    qr_dir = Path(static_folder) / "qrcodes"
    qr_dir.mkdir(parents=True, exist_ok=True)
    return qr_dir


def generate_qr_png(static_folder: str, filename: str, payload_url: str) -> str:
    qr_dir = ensure_qr_dir(static_folder)
    safe_filename = os.path.basename(filename)
    path = qr_dir / safe_filename

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(payload_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    img.save(str(path))
    return safe_filename
