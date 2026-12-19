"""Lager – Inventar-App für zu Hause (Home-Assistant-Add-on)."""
from __future__ import annotations

import contextlib
import hashlib
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Iterator, Literal
from urllib.parse import unquote

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

import datetime as dt
import logging

from . import db, hass, images, labels, settings

log_ = logging.getLogger("lager")
STATIC_DIR = Path(__file__).parent / "static"
# Nur der Ingress-Proxy von Home Assistant darf zugreifen. "*" nur für Entwicklung/Tests.
TRUSTED = {h.strip() for h in os.environ.get("LAGER_TRUSTED", "172.30.32.2").split(",")}
MAX_UPLOAD = 25 * 1024 * 1024



@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init().close()
    hass.api_token()
    if settings.get()["install_integration"]:
        try:
            for step in hass.install():
                log_.warning(step)
        except OSError as exc:  # Add-on läuft trotzdem weiter
            log_.error("Integration konnte nicht installiert werden: %s", exc)
    yield


app = FastAPI(title="Lager", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' blob: data:; media-src 'self' blob:; frame-src 'self' blob:; connect-src 'self'; "
       "object-src 'none'; base-uri 'none'; form-action 'self'")


@app.middleware("http")
async def only_ingress(request: Request, call_next):
    client = request.client.host if request.client else ""
    via_ingress = "*" in TRUSTED or client in TRUSTED
    # Die Lager-Integration in Home Assistant greift direkt mit API-Token zu (nur /api/).
    via_token = request.url.path.startswith("/api/") and hass.check_token(request.headers.get("Authorization"))
    if not (via_ingress or via_token):
        return JSONResponse({"detail": "Zugriff nur über Home Assistant"}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    # Zusätzlicher Schutz: Die Oberfläche lädt nur eigene Dateien und spricht nur mit dem eigenen Server.
    response.headers["Content-Security-Policy"] = CSP
    # Daten nie zwischenspeichern: Safari zeigte sonst nach dem Speichern teils alte Werte an.
    # Fotos und Etiketten setzen ihre eigene Regel.
    if request.url.path.startswith("/api/") and "Cache-Control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
    return response


# --------------------------------------------------------------------------- helpers

def get_db() -> Iterator[sqlite3.Connection]:
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def current_user(request: Request) -> str:
    """Home Assistant gibt den angemeldeten Benutzer über Ingress-Header mit."""
    name = request.headers.get("X-Remote-User-Display-Name") or request.headers.get(
        "X-Remote-User-Name"
    )
    return unquote(name) if name else "Unbekannt"


@contextlib.contextmanager
def tx(conn: sqlite3.Connection):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def load_locations(conn: sqlite3.Connection) -> dict[int, sqlite3.Row]:
    return {r["id"]: r for r in conn.execute("SELECT * FROM locations")}


def location_path(locs: dict[int, sqlite3.Row], loc_id: int | None) -> list[dict]:
    path: list[dict] = []
    seen: set[int] = set()
    while loc_id is not None and loc_id in locs and loc_id not in seen:
        seen.add(loc_id)
        row = locs[loc_id]
        path.append({"id": row["id"], "name": row["name"]})
        loc_id = row["parent_id"]
    return list(reversed(path))


def path_text(locs: dict[int, sqlite3.Row], loc_id: int | None) -> str:
    return " › ".join(p["name"] for p in location_path(locs, loc_id))


def subtree_ids(locs: dict[int, sqlite3.Row], root: int) -> set[int]:
    children: dict[int | None, list[int]] = {}
    for row in locs.values():
        children.setdefault(row["parent_id"], []).append(row["id"])
    result, stack = set(), [root]
    while stack:
        cur = stack.pop()
        if cur in result:
            continue
        result.add(cur)
        stack.extend(children.get(cur, []))
    return result


def item_tags(conn: sqlite3.Connection, item_id: int) -> list[str]:
    return [
        r["name"]
        for r in conn.execute(
            "SELECT t.name FROM tags t JOIN item_tags it ON it.tag_id = t.id "
            "WHERE it.item_id = ? ORDER BY t.name",
            (item_id,),
        )
    ]


def reindex_item(conn: sqlite3.Connection, item_id: int, locs=None) -> None:
    locs = locs if locs is not None else load_locations(conn)
    conn.execute("DELETE FROM items_fts WHERE rowid = ?", (item_id,))
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        return
    conn.execute(
        "INSERT INTO items_fts (rowid, name, description, notes, barcode, tags, location) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            item_id,
            row["name"],
            row["description"],
            row["notes"],
            row["barcode"],
            " ".join(item_tags(conn, item_id)),
            path_text(locs, row["location_id"]) or row["archived_from"],
        ),
    )


def log(conn: sqlite3.Connection, item_id: int, user: str, action: str, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO history (item_id, user, action, detail, at) VALUES (?, ?, ?, ?, ?)",
        (item_id, user, action, detail, time.time()),
    )


def first_photo(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT id, filename FROM photos WHERE item_id = ? AND kind = 'photo' ORDER BY position, id LIMIT 1",
        (item_id,),
    ).fetchone()


def photo_version(filename: str) -> str:
    """Kurze Kennung für die Bild-Adresse: ändert sich beim Drehen, damit kein altes Bild aus dem Cache kommt."""
    return filename[:8]


def item_summary(conn, row, locs) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "code": row["code"],
        "quantity": row["quantity"],
        "unit": row["unit"],
        "min_quantity": row["min_quantity"],
        "location_id": row["location_id"],
        "location": path_text(locs, row["location_id"]),
        "tags": item_tags(conn, row["id"]),
        **({"photo_id": cover["id"], "photo_v": photo_version(cover["filename"])}
           if (cover := first_photo(conn, row["id"])) else {"photo_id": None, "photo_v": ""}),
        "lent_to": row["lent_to"],
        "archived_at": row["archived_at"],
        "archived_reason": row["archived_reason"],
        "archived_from": row["archived_from"],
    }


def set_tags(conn: sqlite3.Connection, item_id: int, tags: list[str]) -> None:
    conn.execute("DELETE FROM item_tags WHERE item_id = ?", (item_id,))
    for raw in tags:
        name = raw.strip()
        if not name:
            continue
        conn.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))
        tag_id = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()["id"]
        conn.execute(
            "INSERT OR IGNORE INTO item_tags (item_id, tag_id) VALUES (?, ?)", (item_id, tag_id)
        )


def unique_code(conn: sqlite3.Connection, table: str, prefix: str) -> str:
    while True:
        code = db.new_code(prefix)
        if not conn.execute(f"SELECT 1 FROM {table} WHERE code = ?", (code,)).fetchone():
            return code


# --------------------------------------------------------------------------- models

class LocationIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    parent_id: int | None = None
    description: str = ""


class LocationPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    parent_id: int | None = None
    move: bool = False  # parent_id nur übernehmen, wenn move=True (None = oberste Ebene)
    description: str | None = None


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    description: str = ""
    location_id: int | None = None
    quantity: int | None = Field(default=None, ge=0)
    min_quantity: int | None = Field(default=None, ge=0)
    unit: str = ""
    barcode: str = ""
    notes: str = ""
    purchase_date: str | None = None
    price: float | None = None
    warranty_until: str | None = None
    lent_to: str = ""
    tags: list[str] = []


ITEM_FIELDS = [f for f in ItemIn.model_fields if f != "tags"]


ARCHIVE_REASONS = ["verbraucht", "verkauft", "verschenkt", "entsorgt", "kaputt", "verloren", "sonstiges"]


class ArchiveIn(BaseModel):
    reason: str = Field(default="", max_length=100)


class RestoreIn(BaseModel):
    location_id: int | None = None
    quantity: int | None = Field(default=None, ge=0)


class QuantityIn(BaseModel):
    delta: int | None = None
    set: int | None = Field(default=None, ge=0)


REPEATS = {"": None, "weekly": (0, 7), "monthly": (1, 0), "quarterly": (3, 0), "halfyear": (6, 0),
           "yearly": (12, 0)}


class ReminderIn(BaseModel):
    text: str = Field(min_length=1, max_length=200)
    due: dt.date
    repeat: str = ""


def next_due(due: dt.date, repeat: str, after: dt.date) -> dt.date:
    """Nächster Termin einer wiederkehrenden Erinnerung, der nach `after` liegt."""
    months, days = REPEATS[repeat]
    start, n = due, 0
    while due <= after:
        n += 1
        if days:
            due = start + dt.timedelta(days=days * n)
        else:
            m = start.month - 1 + months * n
            year, month = start.year + m // 12, m % 12 + 1
            last = (dt.date(year + month // 12, month % 12 + 1, 1) - dt.timedelta(days=1)).day
            due = dt.date(year, month, min(start.day, last))
    return due


def reminders_of(conn, item_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT id, text, due, repeat FROM reminders WHERE item_id = ? ORDER BY due, id", (item_id,))]


class TagPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    color: str | None = None


# --------------------------------------------------------------------------- API

# Archivierte Gegenstände zählen nirgends mit (Suche, Hinweise, Home Assistant) – nur im Archiv.
ACTIVE = "archived_at IS NULL"


@app.get("/api/me")
def me(request: Request):
    return {"name": current_user(request)}


@app.get("/api/stats")
def stats(conn=Depends(get_db)):
    q = lambda sql: conn.execute(sql).fetchone()[0]  # noqa: E731
    return {
        "items": q(f"SELECT COUNT(*) FROM items WHERE {ACTIVE}"),
        "archived": q("SELECT COUNT(*) FROM items WHERE archived_at IS NOT NULL"),
        "locations": q("SELECT COUNT(*) FROM locations"),
        "tags": q("SELECT COUNT(*) FROM tags"),
        "lent": q(f"SELECT COUNT(*) FROM items WHERE lent_to <> '' AND {ACTIVE}"),
        "low_stock": q(
            "SELECT COUNT(*) FROM items WHERE quantity IS NOT NULL "
            f"AND min_quantity IS NOT NULL AND quantity < min_quantity AND {ACTIVE}"
        ),
        # fällig oder in den nächsten 7 Tagen
        "reminders": conn.execute("SELECT COUNT(*) FROM reminders r JOIN items i ON i.id = r.item_id "
                                  "WHERE r.due <= ? AND i.archived_at IS NULL",
                                  ((dt.date.today() + dt.timedelta(days=7)).isoformat(),)).fetchone()[0],
    }


@app.get("/api/ha/summary")
def ha_summary(warranty_days: int = 30, conn=Depends(get_db)):
    """Kennzahlen und Listen für Sensoren, Einkaufsliste und Erinnerungen in Home Assistant."""
    locs = load_locations(conn)
    today = dt.date.today()
    until = (today + dt.timedelta(days=max(0, warranty_days))).isoformat()

    def rows(sql, params=()):
        return conn.execute(sql, params).fetchall()

    def base(r):
        return {"id": r["id"], "name": r["name"], "code": r["code"], "location": path_text(locs, r["location_id"])}

    return {
        "items": conn.execute(f"SELECT COUNT(*) FROM items WHERE {ACTIVE}").fetchone()[0],
        "locations": len(locs),
        "tags": conn.execute("SELECT COUNT(*) FROM tags").fetchone()[0],
        "lent": [
            {**base(r), "lent_to": r["lent_to"], "lent_at": r["lent_at"]}
            for r in rows(f"SELECT * FROM items WHERE lent_to <> '' AND {ACTIVE} ORDER BY lent_at")
        ],
        "low_stock": [
            {**base(r), "quantity": r["quantity"], "min_quantity": r["min_quantity"], "unit": r["unit"]}
            for r in rows("SELECT * FROM items WHERE quantity IS NOT NULL AND min_quantity IS NOT NULL "
                          f"AND quantity < min_quantity AND {ACTIVE} ORDER BY name COLLATE NOCASE")
        ],
        "reminders": [
            {"id": r["id"], "item_id": r["item_id"], "name": r["name"], "code": r["code"],
             "location": path_text(locs, r["location_id"]), "text": r["text"], "due": r["due"],
             "repeat": r["repeat"]}
            for r in rows("SELECT r.*, i.name, i.code, i.location_id FROM reminders r JOIN items i ON i.id = r.item_id "
                          "WHERE r.due <= ? AND i.archived_at IS NULL ORDER BY r.due", (today.isoformat(),))
        ],
        "warranty": [
            {**base(r), "warranty_until": r["warranty_until"]}
            for r in rows("SELECT * FROM items WHERE warranty_until >= ? AND warranty_until <= ? "
                          f"AND {ACTIVE} ORDER BY warranty_until", (today.isoformat(), until))
        ],
    }


@app.get("/api/ha/tag/{code}")
def ha_tag(code: str, conn=Depends(get_db)):
    """Was hinter einem NFC-Tag (Tag-ID „lager-<Code>“) steckt – für die Benachrichtigung."""
    m = CODE_RE.match(code.strip())
    if not m:
        raise HTTPException(400, "Kein Lager-Code")
    c = m.group(1).upper()
    locs = load_locations(conn)
    url_path = f"{hass.panel_path()}/code/{c}"
    if c.startswith("L-"):
        row = conn.execute("SELECT * FROM locations WHERE code = ?", (c,)).fetchone()
        if row is None:
            raise HTTPException(404, "Dieser Code gehört zu keinem Ort (mehr).")
        sub = subtree_ids(locs, row["id"])
        total = conn.execute(
            f"SELECT COUNT(*) FROM items WHERE location_id IN ({','.join('?' * len(sub))})", tuple(sub)
        ).fetchone()[0]
        return {
            "type": "location", "code": c, "name": row["name"], "url_path": url_path,
            "path": path_text(locs, row["parent_id"]),
            "children": sorted((r["name"] for r in locs.values() if r["parent_id"] == row["id"]), key=str.lower),
            "items": [
                {"name": r["name"], "quantity": r["quantity"], "unit": r["unit"], "lent_to": r["lent_to"]}
                for r in conn.execute(
                    "SELECT * FROM items WHERE location_id = ? ORDER BY name COLLATE NOCASE", (row["id"],))
            ],
            "total_items": total,
        }
    row = conn.execute("SELECT * FROM items WHERE code = ?", (c,)).fetchone()
    if row is None:
        raise HTTPException(404, "Dieser Code gehört zu keinem Gegenstand (mehr).")
    return {"type": "item", "code": c, "name": row["name"], "url_path": url_path,
            "path": path_text(locs, row["location_id"]), "quantity": row["quantity"],
            "unit": row["unit"], "lent_to": row["lent_to"], "archived": row["archived_at"] is not None}


# --- Orte

@app.get("/api/locations")
def list_locations(conn=Depends(get_db)):
    locs = load_locations(conn)
    counts = {
        r["location_id"]: r["n"]
        for r in conn.execute("SELECT location_id, COUNT(*) n FROM items GROUP BY location_id")
    }
    result = [
        {
            "id": r["id"],
            "parent_id": r["parent_id"],
            "name": r["name"],
            "code": r["code"],
            "path": path_text(locs, r["id"]),
            "item_count": counts.get(r["id"], 0),
        }
        for r in locs.values()
    ]
    result.sort(key=lambda x: x["path"].lower())
    return result


@app.post("/api/locations", status_code=201)
def create_location(data: LocationIn, conn=Depends(get_db)):
    now = time.time()
    with tx(conn):
        if data.parent_id is not None and not conn.execute(
            "SELECT 1 FROM locations WHERE id = ?", (data.parent_id,)
        ).fetchone():
            raise HTTPException(404, "Übergeordneter Ort nicht gefunden")
        cur = conn.execute(
            "INSERT INTO locations (parent_id, name, description, code, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (data.parent_id, data.name.strip(), data.description, unique_code(conn, "locations", "L"), now, now),
        )
    return get_location(cur.lastrowid, conn)


@app.get("/api/locations/{loc_id}")
def get_location(loc_id: int, conn=Depends(get_db)):
    locs = load_locations(conn)
    row = locs.get(loc_id)
    if row is None:
        raise HTTPException(404, "Ort nicht gefunden")
    children = sorted(
        (
            {
                "id": r["id"],
                "name": r["name"],
                "item_count": conn.execute(
                    "SELECT COUNT(*) FROM items WHERE location_id = ?", (r["id"],)
                ).fetchone()[0],
                "child_count": sum(1 for x in locs.values() if x["parent_id"] == r["id"]),
            }
            for r in locs.values()
            if r["parent_id"] == loc_id
        ),
        key=lambda x: x["name"].lower(),
    )
    items = [
        item_summary(conn, r, locs)
        for r in conn.execute(
            "SELECT * FROM items WHERE location_id = ? ORDER BY name COLLATE NOCASE", (loc_id,)
        )
    ]
    sub = subtree_ids(locs, loc_id)
    total = conn.execute(
        f"SELECT COUNT(*) FROM items WHERE location_id IN ({','.join('?' * len(sub))})",
        tuple(sub),
    ).fetchone()[0]
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "parent_id": row["parent_id"],
        "code": row["code"],
        "path": location_path(locs, loc_id),
        "children": children,
        "items": items,
        "total_items": total,
    }


@app.patch("/api/locations/{loc_id}")
def update_location(loc_id: int, data: LocationPatch, conn=Depends(get_db)):
    with tx(conn):
        locs = load_locations(conn)
        if loc_id not in locs:
            raise HTTPException(404, "Ort nicht gefunden")
        if data.name is not None:
            conn.execute("UPDATE locations SET name = ? WHERE id = ?", (data.name.strip(), loc_id))
        if data.description is not None:
            conn.execute("UPDATE locations SET description = ? WHERE id = ?", (data.description, loc_id))
        if data.move:
            if data.parent_id is not None:
                if data.parent_id not in locs:
                    raise HTTPException(404, "Ziel-Ort nicht gefunden")
                if data.parent_id in subtree_ids(locs, loc_id):
                    raise HTTPException(400, "Ein Ort kann nicht in sich selbst verschoben werden")
            conn.execute("UPDATE locations SET parent_id = ? WHERE id = ?", (data.parent_id, loc_id))
        conn.execute("UPDATE locations SET updated_at = ? WHERE id = ?", (time.time(), loc_id))
        # Ortsnamen stehen im Suchindex -> betroffene Gegenstände neu indizieren
        locs = load_locations(conn)
        sub = subtree_ids(locs, loc_id)
        for r in conn.execute(
            f"SELECT id FROM items WHERE location_id IN ({','.join('?' * len(sub))})", tuple(sub)
        ).fetchall():
            reindex_item(conn, r["id"], locs)
    return get_location(loc_id, conn)


@app.delete("/api/locations/{loc_id}", status_code=204)
def delete_location(loc_id: int, conn=Depends(get_db)):
    with tx(conn):
        if not conn.execute("SELECT 1 FROM locations WHERE id = ?", (loc_id,)).fetchone():
            raise HTTPException(404, "Ort nicht gefunden")
        if conn.execute("SELECT 1 FROM locations WHERE parent_id = ?", (loc_id,)).fetchone() or \
                conn.execute("SELECT 1 FROM items WHERE location_id = ?", (loc_id,)).fetchone():
            raise HTTPException(409, "Der Ort ist nicht leer. Bitte zuerst Inhalt verschieben.")
        names = [r["filename"] for r in conn.execute("SELECT filename FROM photos WHERE location_id = ?", (loc_id,))]
        conn.execute("DELETE FROM locations WHERE id = ?", (loc_id,))
    for n in names:
        images.delete_photo(db.PHOTO_DIR, n)


# --- Gegenstände

@app.get("/api/items")
def list_items(
    q: str = "",
    tag: str = "",
    location: int | None = None,
    low_stock: bool = False,
    lent: bool = False,
    archived: bool = False,
    limit: int = 50,
    offset: int = 0,
    conn=Depends(get_db),
):
    locs = load_locations(conn)
    where, params = [], []
    for term in q.split():
        if len(term) >= 3:
            where.append("items.id IN (SELECT rowid FROM items_fts WHERE items_fts MATCH ?)")
            params.append('"' + term.replace('"', '""') + '"')
        else:
            where.append("(items.name LIKE ? OR items.barcode = ?)")
            params += [f"%{term}%", term]
    if tag:
        where.append(
            "items.id IN (SELECT it.item_id FROM item_tags it JOIN tags t ON t.id = it.tag_id "
            "WHERE t.name = ?)"
        )
        params.append(tag)
    if location is not None:
        sub = subtree_ids(locs, location)
        where.append(f"items.location_id IN ({','.join('?' * len(sub))})")
        params += list(sub)
    if low_stock:
        where.append("quantity IS NOT NULL AND min_quantity IS NOT NULL AND quantity < min_quantity")
    if lent:
        where.append("lent_to <> ''")
    # Treffer im jeweils anderen Bereich zählen („3 weitere im Archiv“)
    other = conn.execute(
        "SELECT COUNT(*) FROM items WHERE " + " AND ".join(where + [ACTIVE if archived else "archived_at IS NOT NULL"]),
        params).fetchone()[0] if (q or tag) else 0
    where.append("archived_at IS NOT NULL" if archived else ACTIVE)
    sql_where = "WHERE " + " AND ".join(where)
    total = conn.execute(f"SELECT COUNT(*) FROM items {sql_where}", params).fetchone()[0]
    if archived:
        order = "name COLLATE NOCASE" if (q or tag) else "archived_at DESC"
    else:
        order = "name COLLATE NOCASE" if (q or tag or location or low_stock or lent) else "updated_at DESC"
    rows = conn.execute(
        f"SELECT * FROM items {sql_where} ORDER BY {order} LIMIT ? OFFSET ?",
        params + [max(1, min(limit, 200)), max(0, offset)],
    ).fetchall()
    return {"total": total, "other": other, "items": [item_summary(conn, r, locs) for r in rows]}


@app.post("/api/items", status_code=201)
def create_item(data: ItemIn, request: Request, conn=Depends(get_db)):
    user = current_user(request)
    now = time.time()
    with tx(conn):
        if data.location_id is not None and not conn.execute(
            "SELECT 1 FROM locations WHERE id = ?", (data.location_id,)
        ).fetchone():
            raise HTTPException(404, "Ort nicht gefunden")
        values = data.model_dump(include=set(ITEM_FIELDS))
        values["name"] = values["name"].strip()
        values["lent_at"] = now if data.lent_to else None
        cols = list(values) + ["code", "created_by", "updated_by", "created_at", "updated_at"]
        cur = conn.execute(
            f"INSERT INTO items ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            list(values.values()) + [unique_code(conn, "items", "G"), user, user, now, now],
        )
        item_id = cur.lastrowid
        set_tags(conn, item_id, data.tags)
        reindex_item(conn, item_id)
        log(conn, item_id, user, "angelegt", path_text(load_locations(conn), data.location_id))
    return get_item(item_id, conn)


@app.get("/api/items/{item_id}")
def get_item(item_id: int, conn=Depends(get_db)):
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Gegenstand nicht gefunden")
    locs = load_locations(conn)
    result = dict(row)
    result["tags"] = item_tags(conn, item_id)
    result["location_path"] = location_path(locs, row["location_id"])
    result["photos"] = [
        {"id": p["id"], "kind": p["kind"], "v": photo_version(p["filename"])}
        for p in conn.execute(
            "SELECT id, kind, filename FROM photos WHERE item_id = ? ORDER BY position, id", (item_id,)
        )
    ]
    result["reminders"] = reminders_of(conn, item_id)
    result["history"] = [
        dict(h)
        for h in conn.execute(
            "SELECT user, action, detail, at FROM history WHERE item_id = ? ORDER BY at DESC, id DESC LIMIT 30",
            (item_id,),
        )
    ]
    return result


@app.patch("/api/items/{item_id}")
def update_item(item_id: int, data: dict, request: Request, conn=Depends(get_db)):
    user = current_user(request)
    unknown = set(data) - set(ItemIn.model_fields)
    if unknown:
        raise HTTPException(400, f"Unbekannte Felder: {', '.join(sorted(unknown))}")
    with tx(conn):
        old = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if old is None:
            raise HTTPException(404, "Gegenstand nicht gefunden")
        merged = {k: old[k] for k in ITEM_FIELDS}
        merged["tags"] = item_tags(conn, item_id)
        merged.update(data)
        try:
            new = ItemIn(**merged)
        except ValidationError as exc:
            raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from exc
        locs = load_locations(conn)
        if new.location_id is not None and new.location_id not in locs:
            raise HTTPException(404, "Ort nicht gefunden")
        if old["archived_at"] is not None and new.location_id is not None:
            raise HTTPException(409, "Der Gegenstand ist archiviert – hol ihn erst aus dem Archiv zurück.")
        values = new.model_dump(include=set(ITEM_FIELDS))
        values["name"] = values["name"].strip()
        values["lent_at"] = old["lent_at"]
        if new.lent_to != old["lent_to"]:
            values["lent_at"] = time.time() if new.lent_to else None
        values.update(updated_by=user, updated_at=time.time())
        conn.execute(
            f"UPDATE items SET {', '.join(f'{k} = ?' for k in values)} WHERE id = ?",
            list(values.values()) + [item_id],
        )
        if "tags" in data:
            set_tags(conn, item_id, new.tags)
        reindex_item(conn, item_id, locs)
        if new.location_id != old["location_id"]:
            log(conn, item_id, user, "verschoben",
                f"{path_text(locs, old['location_id']) or '–'} → {path_text(locs, new.location_id) or '–'}")
        if new.lent_to != old["lent_to"]:
            log(conn, item_id, user, "verliehen" if new.lent_to else "zurück",
                new.lent_to or old["lent_to"])
        if new.quantity != old["quantity"]:
            log(conn, item_id, user, "Menge", f"{old['quantity']} → {new.quantity}")
        changed = [k for k in ("name", "description", "notes", "barcode") if values[k] != old[k]]
        if changed or "tags" in data:
            log(conn, item_id, user, "bearbeitet")
    return get_item(item_id, conn)


@app.post("/api/items/{item_id}/quantity")
def change_quantity(item_id: int, data: QuantityIn, request: Request, conn=Depends(get_db)):
    user = current_user(request)
    with tx(conn):
        row = conn.execute("SELECT quantity FROM items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Gegenstand nicht gefunden")
        old = row["quantity"] or 0
        new = data.set if data.set is not None else max(0, old + (data.delta or 0))
        conn.execute(
            "UPDATE items SET quantity = ?, updated_by = ?, updated_at = ? WHERE id = ?",
            (new, user, time.time(), item_id),
        )
        log(conn, item_id, user, "Menge", f"{row['quantity']} → {new}")
    return {"quantity": new}


@app.post("/api/items/{item_id}/archive")
def archive_item(item_id: int, data: ArchiveIn, request: Request, conn=Depends(get_db)):
    """Gegenstand ins Archiv legen: Er verschwindet aus Orten, Suche und Hinweisen, bleibt aber erhalten."""
    user = current_user(request)
    with tx(conn):
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Gegenstand nicht gefunden")
        if row["archived_at"] is not None:
            raise HTTPException(409, "Der Gegenstand ist schon im Archiv.")
        locs = load_locations(conn)
        reason = data.reason.strip()
        conn.execute(
            "UPDATE items SET archived_at = ?, archived_reason = ?, archived_from = ?, archived_location_id = ?, "
            "location_id = NULL, lent_to = '', lent_at = NULL, updated_by = ?, updated_at = ? WHERE id = ?",
            (time.time(), reason, path_text(locs, row["location_id"]), row["location_id"], user, time.time(), item_id),
        )
        reindex_item(conn, item_id, locs)
        log(conn, item_id, user, "archiviert", reason)
    return get_item(item_id, conn)


@app.post("/api/items/{item_id}/restore")
def restore_item(item_id: int, data: RestoreIn, request: Request, conn=Depends(get_db)):
    """Gegenstand aus dem Archiv zurückholen – an einen Ort und ggf. mit neuer Menge."""
    user = current_user(request)
    with tx(conn):
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Gegenstand nicht gefunden")
        if row["archived_at"] is None:
            raise HTTPException(409, "Der Gegenstand ist nicht im Archiv.")
        locs = load_locations(conn)
        if data.location_id is not None and data.location_id not in locs:
            raise HTTPException(404, "Ort nicht gefunden")
        quantity = row["quantity"]
        if row["quantity"] is not None and data.quantity is not None:
            quantity = data.quantity
        conn.execute(
            "UPDATE items SET archived_at = NULL, archived_reason = '', archived_from = '', "
            "archived_location_id = NULL, location_id = ?, quantity = ?, updated_by = ?, updated_at = ? WHERE id = ?",
            (data.location_id, quantity, user, time.time(), item_id),
        )
        reindex_item(conn, item_id, locs)
        log(conn, item_id, user, "aus dem Archiv geholt", path_text(locs, data.location_id) or "ohne Ort")
    return get_item(item_id, conn)


@app.delete("/api/items/{item_id}", status_code=204)
def delete_item(item_id: int, conn=Depends(get_db)):
    with tx(conn):
        if not conn.execute("SELECT 1 FROM items WHERE id = ?", (item_id,)).fetchone():
            raise HTTPException(404, "Gegenstand nicht gefunden")
        names = [r["filename"] for r in conn.execute("SELECT filename FROM photos WHERE item_id = ?", (item_id,))]
        conn.execute("DELETE FROM items_fts WHERE rowid = ?", (item_id,))
        conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
    for n in names:
        images.delete_photo(db.PHOTO_DIR, n)


# --- Erinnerungen

def _check_repeat(repeat: str) -> None:
    if repeat not in REPEATS:
        raise HTTPException(400, "Unbekannte Wiederholung")


@app.post("/api/items/{item_id}/reminders", status_code=201)
def add_reminder(item_id: int, data: ReminderIn, request: Request, conn=Depends(get_db)):
    _check_repeat(data.repeat)
    with tx(conn):
        if not conn.execute("SELECT 1 FROM items WHERE id = ?", (item_id,)).fetchone():
            raise HTTPException(404, "Gegenstand nicht gefunden")
        conn.execute("INSERT INTO reminders (item_id, text, due, repeat, created_at) VALUES (?, ?, ?, ?, ?)",
                     (item_id, data.text.strip(), data.due.isoformat(), data.repeat, time.time()))
        log(conn, item_id, current_user(request), "Erinnerung", f"{data.text.strip()} ({data.due:%d.%m.%Y})")
    return reminders_of(conn, item_id)


@app.patch("/api/reminders/{rid}")
def update_reminder(rid: int, data: ReminderIn, conn=Depends(get_db)):
    _check_repeat(data.repeat)
    with tx(conn):
        row = conn.execute("SELECT item_id FROM reminders WHERE id = ?", (rid,)).fetchone()
        if row is None:
            raise HTTPException(404, "Erinnerung nicht gefunden")
        conn.execute("UPDATE reminders SET text = ?, due = ?, repeat = ? WHERE id = ?",
                     (data.text.strip(), data.due.isoformat(), data.repeat, rid))
    return reminders_of(conn, row["item_id"])


@app.post("/api/reminders/{rid}/done")
def reminder_done(rid: int, request: Request, conn=Depends(get_db)):
    """Erledigt: Wiederkehrende rücken zum nächsten Termin vor, einmalige verschwinden."""
    with tx(conn):
        row = conn.execute("SELECT * FROM reminders WHERE id = ?", (rid,)).fetchone()
        if row is None:
            raise HTTPException(404, "Erinnerung nicht gefunden")
        if row["repeat"] in REPEATS and row["repeat"]:
            nxt = next_due(dt.date.fromisoformat(row["due"]), row["repeat"], dt.date.today())
            conn.execute("UPDATE reminders SET due = ? WHERE id = ?", (nxt.isoformat(), rid))
            detail = f"{row['text']} – nächster Termin {nxt:%d.%m.%Y}"
        else:
            conn.execute("DELETE FROM reminders WHERE id = ?", (rid,))
            detail = row["text"]
        log(conn, row["item_id"], current_user(request), "erledigt", detail)
    return reminders_of(conn, row["item_id"])


@app.delete("/api/reminders/{rid}", status_code=204)
def delete_reminder(rid: int, conn=Depends(get_db)):
    with tx(conn):
        conn.execute("DELETE FROM reminders WHERE id = ?", (rid,))


@app.get("/api/reminders")
def list_reminders(days: int = 30, conn=Depends(get_db)):
    """Fällige und demnächst fällige Erinnerungen (für die Startseite)."""
    until = (dt.date.today() + dt.timedelta(days=max(0, min(days, 366)))).isoformat()
    locs = load_locations(conn)
    return [
        {"id": r["id"], "item_id": r["item_id"], "name": r["name"], "text": r["text"], "due": r["due"],
         "repeat": r["repeat"], "location": path_text(locs, r["location_id"])}
        for r in conn.execute(
            "SELECT r.*, i.name, i.location_id FROM reminders r JOIN items i ON i.id = r.item_id "
            "WHERE r.due <= ? AND i.archived_at IS NULL ORDER BY r.due, r.id", (until,))
    ]


# --- Fotos

@app.post("/api/items/{item_id}/photos", status_code=201)
async def upload_photo(item_id: int, request: Request, file: UploadFile = File(...),
                       kind: str = "photo", conn=Depends(get_db)):
    if kind not in ("photo", "receipt"):
        raise HTTPException(400, "Unbekannte Fotoart")
    if not conn.execute("SELECT 1 FROM items WHERE id = ?", (item_id,)).fetchone():
        raise HTTPException(404, "Gegenstand nicht gefunden")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Das Foto ist zu groß (max. 25 MB)")
    try:
        name = images.save_photo(data, db.PHOTO_DIR)
    except images.InvalidImage as exc:
        raise HTTPException(400, str(exc)) from exc
    with tx(conn):
        pos = conn.execute(
            "SELECT COALESCE(MAX(position), -1) + 1 FROM photos WHERE item_id = ?", (item_id,)
        ).fetchone()[0]
        cur = conn.execute(
            "INSERT INTO photos (item_id, filename, kind, position, created_at) VALUES (?, ?, ?, ?, ?)",
            (item_id, name, kind, pos, time.time()),
        )
        log(conn, item_id, current_user(request), "Foto hinzugefügt" if kind == "photo" else "Beleg hinzugefügt")
    return {"id": cur.lastrowid, "kind": kind}


@app.get("/api/photos/{photo_id}")
def get_photo(photo_id: int, thumb: bool = False, conn=Depends(get_db)):
    row = conn.execute("SELECT filename FROM photos WHERE id = ?", (photo_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Foto nicht gefunden")
    path = images.photo_path(db.PHOTO_DIR, row["filename"], thumb)
    if not path.exists():
        raise HTTPException(404, "Fotodatei fehlt")
    return FileResponse(path, media_type="image/jpeg",
                        headers={"Cache-Control": "private, max-age=31536000, immutable"})


class RotateIn(BaseModel):
    degrees: Literal[90, -90, 180] = 90


@app.post("/api/photos/{photo_id}/rotate")
def rotate_photo(photo_id: int, data: RotateIn, conn=Depends(get_db)):
    """Foto drehen (90 = im Uhrzeigersinn). Gibt die neue Bild-Kennung zurück."""
    row = conn.execute("SELECT filename FROM photos WHERE id = ?", (photo_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Foto nicht gefunden")
    if not images.photo_path(db.PHOTO_DIR, row["filename"], False).exists():
        raise HTTPException(404, "Fotodatei fehlt")
    new = images.rotate_photo(db.PHOTO_DIR, row["filename"], data.degrees)
    with tx(conn):
        conn.execute("UPDATE photos SET filename = ? WHERE id = ?", (new, photo_id))
    images.delete_photo(db.PHOTO_DIR, row["filename"])
    return {"id": photo_id, "v": photo_version(new)}


@app.post("/api/photos/{photo_id}/cover")
def make_cover(photo_id: int, conn=Depends(get_db)):
    with tx(conn):
        row = conn.execute("SELECT item_id FROM photos WHERE id = ?", (photo_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Foto nicht gefunden")
        conn.execute("UPDATE photos SET position = position + 1 WHERE item_id = ?", (row["item_id"],))
        conn.execute("UPDATE photos SET position = 0 WHERE id = ?", (photo_id,))
    return {"ok": True}


@app.delete("/api/photos/{photo_id}", status_code=204)
def delete_photo(photo_id: int, conn=Depends(get_db)):
    with tx(conn):
        row = conn.execute("SELECT filename FROM photos WHERE id = ?", (photo_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Foto nicht gefunden")
        conn.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
    images.delete_photo(db.PHOTO_DIR, row["filename"])


# --- Tags

@app.get("/api/tags")
def list_tags(conn=Depends(get_db)):
    return [
        dict(r)
        for r in conn.execute(
            "SELECT t.id, t.name, t.color, COUNT(i.id) AS item_count FROM tags t "
            "LEFT JOIN item_tags it ON it.tag_id = t.id "
            "LEFT JOIN items i ON i.id = it.item_id AND i.archived_at IS NULL "
            "GROUP BY t.id ORDER BY t.name COLLATE NOCASE"
        )
    ]


@app.patch("/api/tags/{tag_id}")
def update_tag(tag_id: int, data: TagPatch, conn=Depends(get_db)):
    with tx(conn):
        if not conn.execute("SELECT 1 FROM tags WHERE id = ?", (tag_id,)).fetchone():
            raise HTTPException(404, "Tag nicht gefunden")
        if data.name is not None:
            clash = conn.execute(
                "SELECT id FROM tags WHERE name = ? AND id <> ?", (data.name.strip(), tag_id)
            ).fetchone()
            if clash:  # gleichnamiger Tag existiert -> zusammenführen
                conn.execute(
                    "INSERT OR IGNORE INTO item_tags (item_id, tag_id) "
                    "SELECT item_id, ? FROM item_tags WHERE tag_id = ?", (clash["id"], tag_id))
                conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
                tag_id = clash["id"]
            else:
                conn.execute("UPDATE tags SET name = ? WHERE id = ?", (data.name.strip(), tag_id))
        if data.color is not None:
            conn.execute("UPDATE tags SET color = ? WHERE id = ?", (data.color, tag_id))
        locs = load_locations(conn)
        for r in conn.execute("SELECT item_id FROM item_tags WHERE tag_id = ?", (tag_id,)).fetchall():
            reindex_item(conn, r["item_id"], locs)
    return {"id": tag_id}


@app.delete("/api/tags/{tag_id}", status_code=204)
def delete_tag(tag_id: int, conn=Depends(get_db)):
    with tx(conn):
        ids = [r["item_id"] for r in conn.execute("SELECT item_id FROM item_tags WHERE tag_id = ?", (tag_id,))]
        conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
        locs = load_locations(conn)
        for i in ids:
            reindex_item(conn, i, locs)


# --- Scannen

CODE_RE = re.compile(r"^(?:LAGER:)?([LG]-[A-HJ-NP-Z2-9]{6})$", re.IGNORECASE)


@app.get("/api/scan/{code}")
def scan(code: str, conn=Depends(get_db)):
    """Was verbirgt sich hinter einem gescannten Code?"""
    code = code.strip()
    own = CODE_RE.match(code)
    locs = load_locations(conn)
    if own:
        c = own.group(1).upper()
        if c.startswith("L-"):
            row = conn.execute("SELECT id FROM locations WHERE code = ?", (c,)).fetchone()
            if row:
                return {"type": "location", "code": c, "id": row["id"], "path": path_text(locs, row["id"])}
        else:
            row = conn.execute("SELECT * FROM items WHERE code = ?", (c,)).fetchone()
            if row:
                return {"type": "item", "code": c, "item": item_summary(conn, row, locs)}
        return {"type": "unknown", "code": c}
    # UPC-A (12 Ziffern) und EAN-13 mit führender 0 sind derselbe Code
    variants = {code}
    if code.isdigit() and len(code) == 12:
        variants.add("0" + code)
    if code.isdigit() and len(code) == 13 and code.startswith("0"):
        variants.add(code[1:])
    rows = conn.execute(
        f"SELECT * FROM items WHERE barcode IN ({','.join('?' * len(variants))}) "
        "ORDER BY name COLLATE NOCASE LIMIT 50", tuple(variants),
    ).fetchall()
    if rows:
        return {"type": "items", "code": code, "items": [item_summary(conn, r, locs) for r in rows]}
    # Fremde Barcodes werden bewusst NICHT im Internet nachgeschlagen (seit 0.4.7 entfernt).
    return {"type": "barcode", "code": code}


# --- Etiketten

def _ids(s: str) -> list[int]:
    return [int(x) for x in s.split(",") if x.strip().isdigit()]


@app.get("/api/labels/presets")
def label_presets():
    return [{"id": k, "name": v.name, "cols": v.cols, "rows": v.rows} for k, v in labels.PRESETS.items()]


@app.get("/api/labels.pdf")
def labels_pdf(
    l: str = "", i: str = "", preset: str = "3474", skip: int = 0, outline: bool = False,
    cols: int | None = None, rows: int | None = None, width: float | None = None,
    height: float | None = None, left: float | None = None, top: float | None = None,
    hgap: float = 0, vgap: float = 0, conn=Depends(get_db),
):
    if preset == "custom":
        if None in (cols, rows, width, height, left, top):
            raise HTTPException(400, "Für eigene Bögen bitte alle Maße angeben")
        if not (0 < cols <= 10 and 0 < rows <= 30 and 10 <= width <= 210 and 8 <= height <= 297):
            raise HTTPException(400, "Unplausible Etikettenmaße")
        sheet = labels.Sheet("Eigener Bogen", cols, rows, width, height, left, top, hgap, vgap)
    elif preset in labels.PRESETS:
        sheet = labels.PRESETS[preset]
    else:
        raise HTTPException(400, "Unbekannter Etikettenbogen")
    locs = load_locations(conn)
    result: list[labels.Label] = []
    for lid in _ids(l):
        if lid in locs:
            parent = locs[lid]["parent_id"]
            result.append(labels.Label(locs[lid]["code"], locs[lid]["name"], path_text(locs, parent)))
    for iid in _ids(i):
        row = conn.execute("SELECT name, code, location_id FROM items WHERE id = ?", (iid,)).fetchone()
        if row:
            result.append(labels.Label(row["code"], row["name"], path_text(locs, row["location_id"])))
    if not result:
        raise HTTPException(400, "Keine Etiketten ausgewählt")
    pdf = labels.render(result, sheet, skip=max(0, min(skip, sheet.cols * sheet.rows - 1)), outline=outline)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="lager-etiketten.pdf"'})


# --- Oberfläche

def _asset_version() -> str:
    """Prüfsumme über die Oberflächen-Dateien: ändert sich mit jedem Update."""
    digest = hashlib.sha256()
    for path in sorted(STATIC_DIR.rglob("*")):
        if path.is_file() and path.name != "index.html":
            digest.update(path.relative_to(STATIC_DIR).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


ASSET_VERSION = _asset_version()
# Versionskennung an Skripte/Styles hängen, damit Browser (v. a. Safari) nach einem Update
# nicht die alte Oberfläche aus dem Zwischenspeicher nehmen.
INDEX_HTML = re.sub(r'((?:src|href)="static/[^"?]+)"', rf'\1?v={ASSET_VERSION}"',
                    (STATIC_DIR / "index.html").read_text("utf-8"))


@app.get("/")
def index():
    return Response(INDEX_HTML, media_type="text/html; charset=utf-8",
                    headers={"Cache-Control": "no-cache, no-store, must-revalidate"})


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Export/Import (eigenes Modul; nutzt die Hilfsfunktionen oben)
from . import transfer  # noqa: E402

app.include_router(transfer.router)
