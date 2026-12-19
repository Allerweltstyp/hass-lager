"""Fotos verkleinern und speichern (der Speicher des HA Green ist begrenzt)."""
from __future__ import annotations

import io
import secrets
from pathlib import Path

from PIL import Image, ImageOps

FULL_SIZE = 1600
THUMB_SIZE = 400


class InvalidImage(ValueError):
    pass


def save_photo(data: bytes, photo_dir: Path) -> str:
    """Speichert ein Foto als JPEG (groß + Vorschau) und gibt den Dateinamen zurück."""
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)  # Handyfotos richtig drehen
    except Exception as exc:  # noqa: BLE001 - jede Pillow-Ausnahme heißt: kein Bild
        raise InvalidImage("Die Datei ist kein lesbares Bild.") from exc
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    name = secrets.token_hex(12)
    full = img.copy()
    full.thumbnail((FULL_SIZE, FULL_SIZE))
    full.save(photo_dir / f"{name}.jpg", "JPEG", quality=82, optimize=True)
    thumb = img.copy()
    thumb.thumbnail((THUMB_SIZE, THUMB_SIZE))
    thumb.save(photo_dir / f"{name}_t.jpg", "JPEG", quality=75, optimize=True)
    return name


def import_photo(data: bytes, photo_dir: Path) -> str:
    """Bereits verkleinertes Foto (aus einem Export) unverändert übernehmen, Vorschau neu erzeugen."""
    try:
        Image.open(io.BytesIO(data)).verify()
        img = Image.open(io.BytesIO(data))
        if img.format != "JPEG":
            return save_photo(data, photo_dir)
        img.load()
    except Exception as exc:  # noqa: BLE001
        raise InvalidImage("Die Datei ist kein lesbares Bild.") from exc
    name = secrets.token_hex(12)
    (photo_dir / f"{name}.jpg").write_bytes(data)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    img.thumbnail((THUMB_SIZE, THUMB_SIZE))
    img.save(photo_dir / f"{name}_t.jpg", "JPEG", quality=75, optimize=True)
    return name


def rotate_photo(photo_dir: Path, name: str, degrees: int) -> str:
    """Dreht ein gespeichertes Foto (im Uhrzeigersinn) und speichert es unter neuem Namen.

    Der neue Name sorgt dafür, dass Browser nicht das alte, zwischengespeicherte Bild zeigen.
    """
    turn = {90: Image.Transpose.ROTATE_270, -90: Image.Transpose.ROTATE_90, 270: Image.Transpose.ROTATE_90,
            180: Image.Transpose.ROTATE_180}[degrees]
    with Image.open(photo_path(photo_dir, name, False)) as src:
        img = src.transpose(turn)
    new = secrets.token_hex(12)
    img.save(photo_dir / f"{new}.jpg", "JPEG", quality=90, optimize=True)
    thumb = img.copy()
    thumb.thumbnail((THUMB_SIZE, THUMB_SIZE))
    thumb.save(photo_dir / f"{new}_t.jpg", "JPEG", quality=75, optimize=True)
    return new


def photo_path(photo_dir: Path, name: str, thumb: bool) -> Path:
    return photo_dir / (f"{name}_t.jpg" if thumb else f"{name}.jpg")


def delete_photo(photo_dir: Path, name: str) -> None:
    for thumb in (False, True):
        photo_path(photo_dir, name, thumb).unlink(missing_ok=True)
