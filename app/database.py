import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator, Optional

from app.config import settings

# Omit visually ambiguous characters (0, O, 1, l, I) for readable short slugs.
SLUG_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_expired(expires_at: Optional[str]) -> bool:
    if not expires_at:
        return False
    try:
        parsed = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed <= datetime.now(timezone.utc)
    except ValueError:
        return False


def _connect() -> sqlite3.Connection:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(settings.db_path), timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA busy_timeout=5000;")
    return conn


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL UNIQUE,
                target_url TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                clicks INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                expires_at TEXT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS click_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                link_id INTEGER NOT NULL,
                referer TEXT NOT NULL DEFAULT 'Direct',
                device_type TEXT NOT NULL DEFAULT 'Desktop',
                clicked_at TEXT NOT NULL,
                FOREIGN KEY (link_id) REFERENCES links(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_click_logs_link_clicked
                ON click_logs (link_id, clicked_at DESC);
            """
        )


def serialize_link(row: sqlite3.Row) -> dict[str, Any]:
    expired = is_expired(row["expires_at"])
    is_active = bool(row["is_active"])
    if expired:
        status = "expired"
    elif not is_active:
        status = "inactive"
    else:
        status = "active"
    return {
        "id": row["id"],
        "slug": row["slug"],
        "short_url": f"{settings.base_url}/{row['slug']}",
        "target_url": row["target_url"],
        "title": row["title"],
        "clicks": row["clicks"],
        "is_active": is_active,
        "is_expired": expired,
        "status": status,
        "expires_at": row["expires_at"],
        "created_at": row["created_at"],
    }


def generate_unique_slug(conn: sqlite3.Connection, length: int = 5) -> str:
    for _ in range(20):
        candidate = "".join(secrets.choice(SLUG_ALPHABET) for _ in range(length))
        exists = conn.execute("SELECT 1 FROM links WHERE slug = ?", (candidate,)).fetchone()
        if not exists:
            return candidate
    return "".join(secrets.choice(SLUG_ALPHABET) for _ in range(length + 2))


def get_link_by_slug(slug: str) -> Optional[dict[str, Any]]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM links WHERE slug = ?", (slug.lower(),)).fetchone()
        return serialize_link(row) if row else None


def get_link_by_id(link_id: int) -> Optional[dict[str, Any]]:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM links WHERE id = ?", (link_id,)).fetchone()
        return serialize_link(row) if row else None


def list_links(search: str = "", status: str = "all") -> dict[str, Any]:
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM links ORDER BY id DESC").fetchall()

    all_items = [serialize_link(r) for r in rows]
    summary = {
        "total_links": len(all_items),
        "active_links": sum(1 for item in all_items if item["status"] == "active"),
        "total_clicks": sum(item["clicks"] for item in all_items),
    }

    query = search.strip().lower()
    filtered = []
    for item in all_items:
        if status != "all" and item["status"] != status:
            continue
        if query:
            haystack = f"{item['slug']} {item['title']} {item['target_url']}".lower()
            if query not in haystack:
                continue
        filtered.append(item)

    return {"items": filtered, "summary": summary}


def create_link(
    target_url: str,
    slug: Optional[str] = None,
    title: str = "",
    expires_at: Optional[str] = None,
) -> dict[str, Any]:
    with get_db() as conn:
        final_slug = slug.lower() if slug else generate_unique_slug(conn)
        created_at = utc_now_iso()
        cursor = conn.execute(
            """
            INSERT INTO links (slug, target_url, title, clicks, is_active, expires_at, created_at)
            VALUES (?, ?, ?, 0, 1, ?, ?)
            """,
            (final_slug, target_url, title.strip(), expires_at, created_at),
        )
        row = conn.execute("SELECT * FROM links WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return serialize_link(row)


def update_link(
    link_id: int,
    *,
    slug: Optional[str] = None,
    target_url: Optional[str] = None,
    title: Optional[str] = None,
    is_active: Optional[bool] = None,
    expires_at: Optional[str] = None,
    clear_expires_at: bool = False,
) -> Optional[dict[str, Any]]:
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM links WHERE id = ?", (link_id,)).fetchone()
        if not existing:
            return None

        new_slug = slug.lower() if slug is not None else existing["slug"]
        new_target = target_url if target_url is not None else existing["target_url"]
        new_title = title.strip() if title is not None else existing["title"]
        new_active = int(is_active) if is_active is not None else existing["is_active"]
        if clear_expires_at:
            new_expires = None
        elif expires_at is not None:
            new_expires = expires_at
        else:
            new_expires = existing["expires_at"]

        conn.execute(
            """
            UPDATE links
            SET slug = ?, target_url = ?, title = ?, is_active = ?, expires_at = ?
            WHERE id = ?
            """,
            (new_slug, new_target, new_title, new_active, new_expires, link_id),
        )
        row = conn.execute("SELECT * FROM links WHERE id = ?", (link_id,)).fetchone()
        return serialize_link(row)


def delete_link(link_id: int) -> bool:
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM links WHERE id = ?", (link_id,))
        return cursor.rowcount > 0


def record_click(link_id: int, referer: str, device_type: str) -> None:
    with get_db() as conn:
        conn.execute("UPDATE links SET clicks = clicks + 1 WHERE id = ?", (link_id,))
        conn.execute(
            """
            INSERT INTO click_logs (link_id, referer, device_type, clicked_at)
            VALUES (?, ?, ?, ?)
            """,
            (link_id, referer, device_type, utc_now_iso()),
        )


def get_link_analytics(link_id: int) -> Optional[dict[str, Any]]:
    with get_db() as conn:
        link_row = conn.execute("SELECT * FROM links WHERE id = ?", (link_id,)).fetchone()
        if not link_row:
            return None

        device_rows = conn.execute(
            """
            SELECT device_type, COUNT(*) AS count
            FROM click_logs
            WHERE link_id = ?
            GROUP BY device_type
            """,
            (link_id,),
        ).fetchall()

        referer_rows = conn.execute(
            """
            SELECT referer, COUNT(*) AS count
            FROM click_logs
            WHERE link_id = ?
            GROUP BY referer
            ORDER BY count DESC
            LIMIT 8
            """,
            (link_id,),
        ).fetchall()

        recent_rows = conn.execute(
            """
            SELECT referer, device_type, clicked_at
            FROM click_logs
            WHERE link_id = ?
            ORDER BY id DESC
            LIMIT 25
            """,
            (link_id,),
        ).fetchall()

    devices = {"Mobile": 0, "Desktop": 0}
    for r in device_rows:
        devices[r["device_type"]] = r["count"]

    return {
        "link": serialize_link(link_row),
        "devices": devices,
        "referers": [{"name": r["referer"], "count": r["count"]} for r in referer_rows],
        "recent_clicks": [
            {
                "referer": r["referer"],
                "device_type": r["device_type"],
                "clicked_at": r["clicked_at"],
            }
            for r in recent_rows
        ],
    }


def check_db_health() -> bool:
    with get_db() as conn:
        row = conn.execute("SELECT 1").fetchone()
        return row is not None
