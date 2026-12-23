"""Export und Import: Tabelle (CSV) und Komplettpaket (ZIP mit Fotos)."""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import tempfile
import time
import zipfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response

from . import db, images
from .main import (
    current_user, get_db, item_tags, load_locations, log, path_text, reindex_item, set_tags, tx,
    unique_code,
)

router = APIRouter()

MAX_CSV = 10 * 1024 * 1024
MAX_ROWS = 20000
MAX_ZIP = 4 * 1024 * 1024 * 1024
FORMAT = "lager-export"
FORMAT_VERSION = 1
CODE_RE = re.compile(r"^G-[A-HJ-NP-Z2-9]{6}$")

# Spalten der Tabelle (Reihenfolge des Exports) und erkannte Überschriften beim Import
COLUMNS = [
    ("code", "Code"), ("name", "Name"), ("location", "Ort"), ("tags", "Tags"),
    ("quantity", "Menge"), ("unit", "Einheit"), ("min_quantity", "Mindestbestand"),
    ("barcode", "Barcode"), ("description", "Beschreibung"), ("notes", "Notizen"),
    ("purchase_date", "Kaufdatum"), ("price", "Preis"), ("warranty_until", "Garantie bis"),
    ("lent_to", "Verliehen an"),
]
EXPORT_ONLY = [("lent_at", "Verliehen seit"), ("photos", "Fotos"), ("created_by", "Angelegt von"),
               ("updated_at", "Geändert am"), ("archived_at", "Archiviert am"),
               ("archived_reason", "Archiv-Grund"), ("archived_from", "Zuletzt in")]
ALIASES = {
    "code": ["code", "lager-code", "id"],
    "name": ["name", "gegenstand", "bezeichnung", "artikel", "titel", "item"],
    "location": ["ort", "lagerort", "standort", "location", "platz"],
    "tags": ["tags", "schlagwörter", "schlagworte", "kategorie", "kategorien"],
    "quantity": ["menge", "anzahl", "stück", "stueck", "bestand", "quantity"],
    "unit": ["einheit", "unit"],
    "min_quantity": ["mindestbestand", "mindestmenge", "min", "minimum"],
    "barcode": ["barcode", "ean", "gtin", "upc"],
    "description": ["beschreibung", "description", "details", "info", "infos", "beschreibungstext"],
    "notes": ["notizen", "notiz", "bemerkung", "bemerkungen", "notes", "kommentar"],
    "purchase_date": ["kaufdatum", "gekauft", "gekauft am", "purchase date"],
    "price": ["preis", "kaufpreis", "wert", "price"],
    "warranty_until": ["garantie bis", "garantie", "gewährleistung", "warranty"],
    "lent_to": ["verliehen an", "verliehen", "ausgeliehen an"],
}
EXPORT_SEP = re.compile(r"\s*›\s*")  # so schreibt der Export Pfade
PATH_SEP = re.compile(r"\s*(?:›|>|/|\\)\s*")


# --------------------------------------------------------------------------- Export

def _de_number(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.2f}".replace(".", ",")
    return str(value)


def _date(ts) -> str:
    return dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M") if ts else ""


@router.get("/api/export/items.csv")
def export_csv(conn=Depends(get_db)):
    """Alle Gegenstände als Tabelle – Semikolon + BOM, damit Excel Umlaute und Spalten erkennt."""
    locs = load_locations(conn)
    out = io.StringIO()
    out.write("\ufeff")
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow([label for _, label in COLUMNS + EXPORT_ONLY])
    photo_counts = dict(conn.execute(
        "SELECT item_id, COUNT(*) FROM photos WHERE item_id IS NOT NULL GROUP BY item_id"
    ).fetchall())
    for row in conn.execute("SELECT * FROM items ORDER BY name COLLATE NOCASE"):
        values = {
            **{k: row[k] for k in row.keys()},
            "location": path_text(locs, row["location_id"]),
            "tags": ", ".join(item_tags(conn, row["id"])),
            "price": _de_number(row["price"]),
            "lent_at": _date(row["lent_at"]),
            "updated_at": _date(row["updated_at"]),
            "archived_at": _date(row["archived_at"]),
            "photos": photo_counts.get(row["id"], 0),
        }
        writer.writerow(["" if values.get(k) is None else values[k] for k, _ in COLUMNS + EXPORT_ONLY])
    name = f"lager-{time.strftime('%Y-%m-%d')}.csv"
    return Response(out.getvalue().encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _rows(conn, sql: str) -> list[dict]:
    return [dict(r) for r in conn.execute(sql)]


@router.get("/api/export/full.zip")
def export_zip(background: BackgroundTasks, conn=Depends(get_db)):
    """Komplettpaket: alle Daten als JSON plus alle Fotos und Belege."""
    cleanup_exports()
    version = conn.execute("SELECT version FROM schema_version").fetchone()["version"]
    data = {
        "locations": _rows(conn, "SELECT * FROM locations ORDER BY id"),
        "items": _rows(conn, "SELECT * FROM items ORDER BY id"),
        "tags": _rows(conn, "SELECT * FROM tags ORDER BY id"),
        "item_tags": _rows(conn, "SELECT * FROM item_tags"),
        "photos": _rows(conn, "SELECT * FROM photos ORDER BY id"),
        "history": _rows(conn, "SELECT * FROM history ORDER BY id"),
        "reminders": _rows(conn, "SELECT * FROM reminders ORDER BY id"),
    }
    manifest = {"format": FORMAT, "version": FORMAT_VERSION, "schema": version,
                "exported_at": time.time(), "items": len(data["items"]),
                "locations": len(data["locations"]), "photos": len(data["photos"])}
    tmp = tempfile.NamedTemporaryFile(prefix="lager-export-", suffix=".zip", dir=db.DATA_DIR, delete=False)
    tmp.close()
    path = Path(tmp.name)
    try:
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest, indent=1), compress_type=zipfile.ZIP_DEFLATED)
            zf.writestr("data.json", json.dumps(data, ensure_ascii=False), compress_type=zipfile.ZIP_DEFLATED)
            for p in data["photos"]:
                src = images.photo_path(db.PHOTO_DIR, p["filename"], False)
                if src.exists():  # JPEGs sind schon komprimiert
                    zf.write(src, f"photos/{p['filename']}.jpg", compress_type=zipfile.ZIP_STORED)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    background.add_task(path.unlink, missing_ok=True)
    return FileResponse(path, media_type="application/zip",
                        filename=f"lager-komplett-{time.strftime('%Y-%m-%d')}.zip")


# --------------------------------------------------------------------------- CSV-Import

def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise HTTPException(400, "Die Datei ist keine lesbare Textdatei (CSV).")


def _header_map(header: list[str]) -> dict[int, str]:
    lookup = {alias: key for key, names in ALIASES.items() for alias in names}
    result = {}
    for i, h in enumerate(header):
        key = lookup.get(h.strip().lower().rstrip(":"))
        if key and key not in result.values():
            result[i] = key
    return result


def _int(value: str, field: str) -> int | None:
    v = value.strip().replace(".", "").replace(" ", "")
    if not v:
        return None
    if not v.isdigit():
        raise ValueError(f"{field}: „{value}“ ist keine ganze Zahl")
    return int(v)


def _price(value: str) -> float | None:
    v = value.strip().replace("€", "").replace("EUR", "").replace(" ", "")
    if not v:
        return None
    if "," in v:  # deutsches Format 1.234,50
        v = v.replace(".", "").replace(",", ".")
    try:
        return round(float(v), 2)
    except ValueError:
        raise ValueError(f"Preis: „{value}“ ist keine Zahl") from None


def _iso_date(value: str, field: str) -> str | None:
    v = value.strip()
    if not v:
        return None
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d %H:%M", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"{field}: „{value}“ ist kein Datum (z. B. 31.12.2025)")


def parse_csv(raw: bytes) -> tuple[list[dict], list[dict], list[str]]:
    """Liest die Tabelle. Gibt (gültige Zeilen, Fehler, erkannte Spalten) zurück."""
    text = _decode(raw)
    first = text.split("\n", 1)[0]
    delim = max([";", ",", "\t"], key=first.count)
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    try:
        header = next(reader)
    except StopIteration:
        raise HTTPException(400, "Die Datei ist leer.") from None
    cols = _header_map(header)
    if "name" not in cols.values():
        raise HTTPException(400, "Spalte „Name“ fehlt. Die erste Zeile braucht Überschriften, "
                                 "mindestens „Name“ (z. B. Name;Ort;Tags;Menge).")
    rows, errors = [], []
    for line_no, values in enumerate(reader, start=2):
        if len(rows) + len(errors) >= MAX_ROWS:
            raise HTTPException(400, f"Höchstens {MAX_ROWS} Zeilen pro Import.")
        if not any(v.strip() for v in values):
            continue
        rec = {key: (values[i] if i < len(values) else "") for i, key in cols.items()}
        try:
            row = {"line": line_no, "fields": set(rec)}
            row["name"] = rec["name"].strip()
            if not row["name"]:
                raise ValueError("Name fehlt")
            if len(row["name"]) > 300:
                raise ValueError("Name ist zu lang")
            for key in ("description", "notes", "unit", "barcode", "lent_to"):
                if key in rec:
                    row[key] = rec[key].strip()
            if "code" in rec:
                row["code"] = rec["code"].strip().upper()
            if "location" in rec:
                row["location"] = rec["location"].strip()
            if "tags" in rec:
                row["tags"] = [t.strip() for t in re.split(r"[,;|]", rec["tags"]) if t.strip()]
            if "quantity" in rec:
                row["quantity"] = _int(rec["quantity"], "Menge")
            if "min_quantity" in rec:
                row["min_quantity"] = _int(rec["min_quantity"], "Mindestbestand")
            if "price" in rec:
                row["price"] = _price(rec["price"])
            if "purchase_date" in rec:
                row["purchase_date"] = _iso_date(rec["purchase_date"], "Kaufdatum")
            if "warranty_until" in rec:
                row["warranty_until"] = _iso_date(rec["warranty_until"], "Garantie bis")
            rows.append(row)
        except ValueError as exc:
            errors.append({"line": line_no, "message": str(exc)})
    return rows, errors, [label for key, label in COLUMNS if key in cols.values()]


def _find_location(locs: dict, parent: int | None, name: str) -> int | None:
    for row in locs.values():
        if row["parent_id"] == parent and row["name"].strip().lower() == name.lower():
            return row["id"]
    return None


def _split_location(locs: dict, text: str) -> list[str]:
    """Zerlegt einen Orts-Pfad in Namen.

    Trennzeichen dürfen auch in Ortsnamen vorkommen („Kabel/Adapter“). Deshalb gilt der längste
    Abschnitt, den es als Ort schon gibt. Enthält der Pfad „›“, trennt nur dieses Zeichen neue Orte.
    """
    sep = EXPORT_SEP if "›" in text else PATH_SEP
    seps = [m.span() for m in sep.finditer(text)]
    starts = [0] + [end for _, end in seps]
    ends = [start for start, _ in seps] + [len(text)]
    parts: list[str] = []
    parent, known, i = None, True, 0
    while i < len(starts):
        found, last = None, i
        if known:
            for last in range(len(ends) - 1, i - 1, -1):
                found = _find_location(locs, parent, text[starts[i]:ends[last]])
                if found is not None:
                    break
        if found is not None:
            parts.append(locs[found]["name"].strip())
            parent = found
        elif starts[i] < ends[i]:  # leere Abschnitte („Keller//Regal“) überspringen
            parts.append(text[starts[i]:ends[i]])
            known = False
        i = last + 1
    return parts


def _plan(conn, rows: list[dict]) -> dict:
    locs = load_locations(conn)
    new_paths: list[str] = []
    create = update = 0
    for row in rows:
        existing = None
        if row.get("code"):
            existing = conn.execute("SELECT id FROM items WHERE code = ?", (row["code"],)).fetchone()
        if existing:
            update += 1
        else:
            create += 1
        parent, missing = None, False
        for depth, part in enumerate(row.get("location") or []):
            found = None if missing else _find_location(locs, parent, part)
            if found is None:
                missing = True
                text = " › ".join(row["location"][: depth + 1])
                if text not in new_paths:
                    new_paths.append(text)
            parent = found
    return {"create": create, "update": update, "new_locations": new_paths}


def _ensure_path(conn, locs: dict, parts: list[str]) -> int | None:
    parent = None
    now = time.time()
    for part in parts:
        found = _find_location(locs, parent, part)
        if found is None:
            cur = conn.execute(
                "INSERT INTO locations (parent_id, name, code, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (parent, part[:200], unique_code(conn, "locations", "L"), now, now),
            )
            found = cur.lastrowid
            locs[found] = conn.execute("SELECT * FROM locations WHERE id = ?", (found,)).fetchone()
        parent = found
    return parent


PLAIN = ["name", "description", "notes", "unit", "barcode", "lent_to", "quantity", "min_quantity",
         "price", "purchase_date", "warranty_until"]


@router.post("/api/import/csv")
async def import_csv(request: Request, file: UploadFile = File(...), apply: bool = False,
                     conn=Depends(get_db)):
    """Ohne apply nur Vorschau. Mit apply wird übernommen (vorher automatische Sicherung)."""
    raw = await file.read(MAX_CSV + 1)
    if len(raw) > MAX_CSV:
        raise HTTPException(413, "Die Datei ist zu groß (max. 10 MB).")
    rows, errors, columns = parse_csv(raw)
    locs = load_locations(conn)
    for row in rows:
        if "location" in row:
            row["location"] = _split_location(locs, row["location"])
    plan = _plan(conn, rows)
    result = {"columns": columns, "rows": len(rows), "errors": errors[:50], "error_count": len(errors),
              **plan, "sample": [r["name"] for r in rows[:5]], "applied": False}
    if not apply:
        return result
    if not rows:
        raise HTTPException(400, "Keine gültigen Zeilen zum Übernehmen.")
    user = current_user(request)
    db.backup("vor-import")
    now = time.time()
    with tx(conn):
        locs = load_locations(conn)
        for row in rows:
            values = {k: row[k] for k in PLAIN if k in row}
            if "location" in row:
                values["location_id"] = _ensure_path(conn, locs, row["location"]) if row["location"] else None
            existing = None
            if row.get("code"):
                existing = conn.execute("SELECT * FROM items WHERE code = ?", (row["code"],)).fetchone()
            if existing:
                if existing["archived_at"] is not None:
                    values.pop("location_id", None)  # archiviert bleibt archiviert (ohne Ort)
                if "lent_to" in values and values["lent_to"] != existing["lent_to"]:
                    values["lent_at"] = now if values["lent_to"] else None
                values.update(updated_by=user, updated_at=now)
                conn.execute(f"UPDATE items SET {', '.join(f'{k} = ?' for k in values)} WHERE id = ?",
                             [*values.values(), existing["id"]])
                item_id = existing["id"]
                if "tags" in row:
                    set_tags(conn, item_id, row["tags"])
                log(conn, item_id, user, "importiert", "aktualisiert")
            else:
                # Vorhandene Etiketten-Codes übernehmen, damit gedruckte Etiketten gültig bleiben
                code = row.get("code") if CODE_RE.match(row.get("code") or "") else None
                if code and conn.execute("SELECT 1 FROM items WHERE code = ?", (code,)).fetchone():
                    code = None
                values["lent_at"] = now if values.get("lent_to") else None
                values.update(code=code or unique_code(conn, "items", "G"), created_by=user,
                              updated_by=user, created_at=now, updated_at=now)
                cur = conn.execute(
                    f"INSERT INTO items ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})",
                    list(values.values()),
                )
                item_id = cur.lastrowid
                set_tags(conn, item_id, row.get("tags", []))
                log(conn, item_id, user, "importiert", path_text(locs, values.get("location_id")))
            reindex_item(conn, item_id, locs)
    result["applied"] = True
    return result


# --------------------------------------------------------------------------- Komplettpaket zurückspielen

TABLES = {
    "locations": ["id", "parent_id", "name", "description", "code", "created_at", "updated_at"],
    "items": ["id", "name", "description", "location_id", "quantity", "min_quantity", "unit", "barcode",
              "notes", "purchase_date", "price", "warranty_until", "lent_to", "lent_at", "code",
              "created_by", "updated_by", "created_at", "updated_at",
              "archived_at", "archived_reason", "archived_from", "archived_location_id"],
    "tags": ["id", "name", "color"],
    "item_tags": ["item_id", "tag_id"],
    "history": ["id", "item_id", "user", "action", "detail", "at"],
    "reminders": ["id", "item_id", "text", "due", "repeat", "created_at"],
}
# Spalten, die ältere Pakete noch nicht kennen (NOT NULL mit Vorgabewert)
DEFAULTS = {"archived_reason": "", "archived_from": ""}
SAFE_PHOTO = re.compile(r"^[0-9a-f]{8,64}$")


@router.post("/api/import/full")
async def import_zip(file: UploadFile = File(...), conn=Depends(get_db)):
    """Komplettpaket zurückspielen – nur in ein leeres Lager, damit nichts überschrieben wird."""
    if conn.execute("SELECT (SELECT COUNT(*) FROM items) + (SELECT COUNT(*) FROM locations)").fetchone()[0]:
        raise HTTPException(409, "Ein Komplettpaket kann nur in ein leeres Lager eingespielt werden. "
                                 "Für Ergänzungen bitte den Tabellen-Import nutzen.")
    with tempfile.TemporaryFile(dir=db.DATA_DIR) as tmp:
        size = 0
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_ZIP:
                raise HTTPException(413, "Die Datei ist zu groß.")
            tmp.write(chunk)
        tmp.seek(0)
        try:
            zf = zipfile.ZipFile(tmp)
            manifest = json.loads(zf.read("manifest.json"))
            data = json.loads(zf.read("data.json"))
        except (zipfile.BadZipFile, KeyError, ValueError):
            raise HTTPException(400, "Das ist kein Lager-Komplettpaket (ZIP aus „Alles exportieren“).") from None
        if manifest.get("format") != FORMAT or manifest.get("version", 0) > FORMAT_VERSION:
            raise HTTPException(400, "Unbekanntes oder neueres Paketformat – bitte die App aktualisieren.")
        db.backup("vor-wiederherstellung")
        written: list[str] = []
        try:
            with tx(conn):
                conn.execute("PRAGMA defer_foreign_keys = ON")  # Reihenfolge der Orte egal
                for table, cols in TABLES.items():
                    for rec in data.get(table, []):
                        conn.execute(
                            f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                            [rec.get(c) if rec.get(c) is not None else DEFAULTS.get(c) for c in cols],
                        )
                names = set(zf.namelist())
                for rec in data.get("photos", []):
                    src = f"photos/{rec.get('filename')}.jpg"
                    if not SAFE_PHOTO.match(str(rec.get("filename"))) or src not in names:
                        continue
                    if zf.getinfo(src).file_size > 50 * 1024 * 1024:
                        continue
                    try:
                        name = images.import_photo(zf.read(src), db.PHOTO_DIR)
                    except images.InvalidImage:
                        continue
                    written.append(name)
                    conn.execute(
                        "INSERT INTO photos (id, item_id, location_id, filename, kind, position, created_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (rec.get("id"), rec.get("item_id"), rec.get("location_id"), name,
                         rec.get("kind") or "photo", rec.get("position") or 0, rec.get("created_at") or time.time()),
                    )
                locs = load_locations(conn)
                for (item_id,) in conn.execute("SELECT id FROM items").fetchall():
                    reindex_item(conn, item_id, locs)
                problem = conn.execute("PRAGMA foreign_key_check").fetchone()
                if problem:
                    raise HTTPException(400, "Das Paket ist beschädigt (fehlende Verweise).")
        except Exception:
            for name in written:
                images.delete_photo(db.PHOTO_DIR, name)
            raise
    return {"items": len(data.get("items", [])), "locations": len(data.get("locations", [])),
            "photos": len(written)}


def cleanup_exports() -> None:
    """Reste abgebrochener Exporte entfernen."""
    for p in db.DATA_DIR.glob("lager-export-*.zip"):
        if time.time() - p.stat().st_mtime > 3600:
            p.unlink(missing_ok=True)

