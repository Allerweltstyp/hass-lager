"""QR-Etiketten als PDF für A4-Etikettenbögen (ohne große PDF-Bibliothek)."""
from __future__ import annotations

import zlib
from dataclasses import dataclass

import segno

MM = 72 / 25.4  # PDF-Punkte pro Millimeter
PAGE_W, PAGE_H = 210 * MM, 297 * MM


@dataclass
class Sheet:
    name: str
    cols: int
    rows: int
    width: float  # mm
    height: float
    left: float
    top: float
    hgap: float = 0.0
    vgap: float = 0.0


PRESETS: dict[str, Sheet] = {
    "3474": Sheet("Zweckform 3474 – 70 × 37 mm (24)", 3, 8, 70, 37, 0, 0.5),
    "3475": Sheet("Zweckform 3475 – 70 × 36 mm (24)", 3, 8, 70, 36, 0, 4.5),
    "3666": Sheet("Zweckform 3666 – 38 × 21,2 mm (65)", 5, 13, 38, 21.2, 10, 10.7),
    "L7160": Sheet("Avery L7160 – 63,5 × 38,1 mm (21)", 3, 7, 63.5, 38.1, 7.2, 15.1, 2.5, 0),
    "L7163": Sheet("Avery L7163 – 99,1 × 38,1 mm (14)", 2, 7, 99.1, 38.1, 4.7, 15.1, 2.5, 0),
}


@dataclass
class Label:
    code: str
    title: str
    subtitle: str = ""


def _pdf_text(s: str) -> str:
    raw = s.encode("cp1252", errors="replace").decode("latin-1")
    return raw.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _width(s: str, size: float, bold: bool = False) -> float:
    """Grobe Textbreite für Helvetica (reicht zum Kürzen/Umbrechen)."""
    narrow = set("iljtfrI.,;:'|!() ")
    wide = set("mwMWÄÖÜOQGDHNU")
    w = sum(0.28 if c in narrow else 0.83 if c in wide else 0.56 for c in s)
    return w * size * (1.06 if bold else 1.0)


def _fit(s: str, size: float, max_w: float, bold: bool = False) -> str:
    if _width(s, size, bold) <= max_w:
        return s
    while s and _width(s + "…", size, bold) > max_w:
        s = s[:-1]
    return s.rstrip() + "…"


def _fit_left(s: str, size: float, max_w: float) -> str:
    """Kürzt vorne – beim Ortspfad ist das Ende (der nächste Ort) am wichtigsten."""
    if _width(s, size) <= max_w:
        return s
    while s and _width("…" + s, size) > max_w:
        s = s[1:]
    return "…" + s.lstrip()


def _wrap(s: str, size: float, max_w: float, lines: int, bold: bool = False) -> list[str]:
    words, out, cur = s.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if _width(test, size, bold) <= max_w or not cur:
            cur = test
        else:
            out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    if len(out) > lines:
        out = out[: lines - 1] + [" ".join(out[lines - 1:])]
    return [_fit(line, size, max_w, bold) for line in out]


def _qr_ops(code: str, x: float, y: float, size: float) -> list[str]:
    qr = segno.make(code, error="m", micro=False)
    matrix = qr.matrix
    n = len(matrix)
    m = size / n
    ops = []
    for r, row in enumerate(matrix):
        c = 0
        while c < n:
            if row[c]:
                start = c
                while c < n and row[c]:
                    c += 1
                ops.append(f"{x + start * m:.3f} {y + size - (r + 1) * m:.3f} {(c - start) * m + 0.01:.3f} {m + 0.01:.3f} re")
            else:
                c += 1
    ops.append("f")
    return ops


def _label_ops(label: Label, x: float, y: float, w: float, h: float) -> list[str]:
    pad = min(2.0 * MM, h * 0.1)
    qr = min(h - 2 * pad, w * 0.45)
    ops = ["0 g"] + _qr_ops(label.code, x + pad, y + (h - qr) / 2, qr)
    tx = x + pad + qr + 1.5 * MM
    tw = x + w - pad - tx
    small = max(5.0, min(7.0, h / MM * 0.28))
    big = max(6.5, min(12.0, h / MM * 0.38))
    title = _wrap(label.title, big, tw, 2, bold=True)
    lines: list[tuple[str, float, str]] = [(t, big, "F2") for t in title]
    if label.subtitle:
        lines.append((_fit_left(label.subtitle, small, tw), small, "F1"))
    lines.append((label.code, small, "F3"))
    total = sum(s * 1.2 for _, s, _ in lines)
    cy = y + h / 2 + total / 2
    for text, size, font in lines:
        cy -= size * 1.2
        ops.append(f"BT /{font} {size:.2f} Tf {tx:.3f} {cy + size * 0.2:.3f} Td ({_pdf_text(text)}) Tj ET")
    return ops


def render(labels: list[Label], sheet: Sheet, skip: int = 0, outline: bool = False) -> bytes:
    per_page = sheet.cols * sheet.rows
    slots: list[Label | None] = [None] * max(0, skip) + list(labels)
    pages: list[list[str]] = []
    for start in range(0, max(len(slots), 1), per_page):
        ops: list[str] = []
        for i, label in enumerate(slots[start:start + per_page]):
            if label is None:
                continue
            col, row = i % sheet.cols, i // sheet.cols
            x = (sheet.left + col * (sheet.width + sheet.hgap)) * MM
            y_top = (sheet.top + row * (sheet.height + sheet.vgap)) * MM
            w, h = sheet.width * MM, sheet.height * MM
            y = PAGE_H - y_top - h
            if outline:
                ops.append(f"0.8 G 0.3 w {x:.3f} {y:.3f} {w:.3f} {h:.3f} re S")
            ops += _label_ops(label, x, y, w, h)
        pages.append(ops)

    objects: list[bytes] = []

    def add(obj: bytes) -> int:
        objects.append(obj)
        return len(objects)

    catalog = add(b"")  # Platzhalter, später gesetzt
    pages_id = add(b"")
    fonts = {
        "F1": add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"),
        "F2": add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"),
        "F3": add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>"),
    }
    font_dict = " ".join(f"/{k} {v} 0 R" for k, v in fonts.items())
    kids = []
    for ops in pages:
        stream = zlib.compress("\n".join(ops).encode("latin-1"))
        content = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(stream) + stream + b"\nendstream")
        kids.append(add(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {PAGE_W:.2f} {PAGE_H:.2f}] "
            f"/Resources << /Font << {font_dict} >> >> /Contents {content} 0 R >>".encode()
        ))
    objects[catalog - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode()
    )

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
