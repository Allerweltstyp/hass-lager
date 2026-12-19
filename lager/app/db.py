"""SQLite-Datenbank: Verbindung, Schema-Migrationen und Suchindex."""
from __future__ import annotations

import os
import secrets
import sqlite3
import time
from pathlib import Path

DATA_DIR = Path(os.environ.get("LAGER_DATA_DIR", "/data"))
DB_PATH = DATA_DIR / "lager.db"
PHOTO_DIR = DATA_DIR / "photos"
BACKUP_DIR = DATA_DIR / "backups"

# Jede Migration ist eine Liste von SQL-Anweisungen. Neue Migrationen werden
# NUR angehängt, bestehende nie verändert.
MIGRATIONS: list[list[str]] = [
    [
        """CREATE TABLE locations (
            id INTEGER PRIMARY KEY,
            parent_id INTEGER REFERENCES locations(id),
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL UNIQUE,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )""",
        "CREATE INDEX idx_locations_parent ON locations(parent_id)",
        """CREATE TABLE items (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            location_id INTEGER REFERENCES locations(id),
            quantity INTEGER,
            min_quantity INTEGER,
            unit TEXT NOT NULL DEFAULT '',
            barcode TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            purchase_date TEXT,
            price REAL,
            warranty_until TEXT,
            lent_to TEXT NOT NULL DEFAULT '',
            lent_at REAL,
            code TEXT NOT NULL UNIQUE,
            created_by TEXT NOT NULL DEFAULT '',
            updated_by TEXT NOT NULL DEFAULT '',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )""",
        "CREATE INDEX idx_items_location ON items(location_id)",
        "CREATE INDEX idx_items_barcode ON items(barcode)",
        """CREATE TABLE tags (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE COLLATE NOCASE,
            color TEXT NOT NULL DEFAULT ''
        )""",
        """CREATE TABLE item_tags (
            item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
            PRIMARY KEY (item_id, tag_id)
        )""",
        """CREATE TABLE photos (
            id INTEGER PRIMARY KEY,
            item_id INTEGER REFERENCES items(id) ON DELETE CASCADE,
            location_id INTEGER REFERENCES locations(id) ON DELETE CASCADE,
            filename TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'photo',
            position INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL
        )""",
        "CREATE INDEX idx_photos_item ON photos(item_id)",
        """CREATE TABLE history (
            id INTEGER PRIMARY KEY,
            item_id INTEGER REFERENCES items(id) ON DELETE CASCADE,
            user TEXT NOT NULL DEFAULT '',
            action TEXT NOT NULL,
            detail TEXT NOT NULL DEFAULT '',
            at REAL NOT NULL
        )""",
        "CREATE INDEX idx_history_item ON history(item_id)",
        # Trigram-Index: findet auch Wortteile ("maschine" in "Bohrmaschine").
        """CREATE VIRTUAL TABLE items_fts USING fts5(
            name, description, notes, barcode, tags, location,
            tokenize = 'trigram case_sensitive 0'
        )""",
    ],
    # 2: Zwischenspeicher für Produktdaten zu Barcodes
    [
        """CREATE TABLE barcode_cache (
            code TEXT PRIMARY KEY,
            data TEXT NOT NULL DEFAULT '',
            fetched_at REAL NOT NULL
        )""",
    ],
    # 3: „nicht gefunden“-Einträge verwerfen, die bis 0.2.2 auch bei Verbindungsfehlern entstanden
    [
        "DELETE FROM barcode_cache WHERE data = ''",
    ],
    # 4: Eigene Erinnerungen am Gegenstand (z. B. „Batterie wechseln“, jährlich)
    [
        """CREATE TABLE reminders (
            id INTEGER PRIMARY KEY,
            item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            text TEXT NOT NULL,
            due TEXT NOT NULL,
            repeat TEXT NOT NULL DEFAULT '',
            created_at REAL NOT NULL
        )""",
        "CREATE INDEX idx_reminders_due ON reminders(due)",
        "CREATE INDEX idx_reminders_item ON reminders(item_id)",
    ],
    # 5: Produktdaten-Abfrage entfernt (0.4.7) – zwischengespeicherte Ergebnisse löschen
    [
        "DROP TABLE IF EXISTS barcode_cache",
    ],
    # 6: Archiv für Dinge, die man nicht mehr hat (verbraucht, verkauft …) – zum Zurückholen
    [
        "ALTER TABLE items ADD COLUMN archived_at REAL",
        "ALTER TABLE items ADD COLUMN archived_reason TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE items ADD COLUMN archived_from TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE items ADD COLUMN archived_location_id INTEGER",
        "CREATE INDEX idx_items_archived ON items(archived_at)",
    ],
]


def new_code(prefix: str) -> str:
    """Kurzer, gut lesbarer Code für QR-Etiketten (ohne 0/O/1/I)."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return prefix + "-" + "".join(secrets.choice(alphabet) for _ in range(6))


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def backup(reason: str) -> Path | None:
    """Konsistente Kopie der Datenbank anlegen (alte Kopien werden aufgeräumt)."""
    if not DB_PATH.exists():
        return None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    target = BACKUP_DIR / f"lager-{time.strftime('%Y%m%d-%H%M%S')}-{reason}.db"
    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(target)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    backups = sorted(BACKUP_DIR.glob("lager-*.db"))
    for old in backups[:-10]:
        old.unlink(missing_ok=True)
    return target


def migrate(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
    row = conn.execute("SELECT version FROM schema_version").fetchone()
    current = row["version"] if row else 0
    if current > len(MIGRATIONS):
        raise RuntimeError(
            f"Datenbank-Version {current} ist neuer als diese App ({len(MIGRATIONS)}). "
            "Bitte die neuere Version der App installieren."
        )
    if current == len(MIGRATIONS):
        return
    if current > 0:
        backup(f"vor-migration-{current + 1}")
    for version in range(current, len(MIGRATIONS)):
        conn.execute("BEGIN")
        try:
            for stmt in MIGRATIONS[version]:
                conn.execute(stmt)
            conn.execute("DELETE FROM schema_version")
            conn.execute("INSERT INTO schema_version (version) VALUES (?)", (version + 1,))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def init() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    conn = connect()
    migrate(conn)
    return conn

