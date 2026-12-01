"""告警历史、静默与操作审计（SQLite 持久化）。

表结构：
- alert_history：按指纹记录每条告警的起止时间
- silences：静默规则（按主机 + 到期时间）
- audit：写操作审计日志
"""
from __future__ import annotations

import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR.parent / "data"))
DB_FILE = DATA_DIR / "history.db"


@contextmanager
def _conn():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_FILE, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init() -> None:
    with _conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS alert_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fingerprint TEXT NOT NULL,
                name TEXT,
                severity TEXT,
                host TEXT,
                instance TEXT,
                summary TEXT,
                started_at INTEGER,
                ended_at INTEGER
            );
            CREATE INDEX IF NOT EXISTS idx_alert_started ON alert_history(started_at);
            CREATE INDEX IF NOT EXISTS idx_alert_fp ON alert_history(fingerprint, ended_at);

            CREATE TABLE IF NOT EXISTS silences (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                host TEXT NOT NULL,
                note TEXT,
                minutes INTEGER,
                created_by TEXT,
                created_at INTEGER,
                expires_at INTEGER
            );

            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts INTEGER,
                username TEXT,
                action TEXT,
                target TEXT,
                detail TEXT,
                ip TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit(ts);
            """
        )
        # 上次进程退出时未结束的告警，统一标记为已结束，避免永远挂着
        conn.execute(
            "UPDATE alert_history SET ended_at = ? WHERE ended_at IS NULL",
            (int(time.time() * 1000),),
        )


def fingerprint(alert: Dict[str, Any]) -> str:
    return f"{alert.get('name', '')}|{alert.get('host') or alert.get('instance', '')}"


# ---------------------------------------------------------------- 告警历史

def open_alert(alert: Dict[str, Any]) -> int:
    fp = fingerprint(alert)
    started = int(alert.get("activeAt") or time.time() * 1000)
    with _conn() as conn:
        row = conn.execute(
            "SELECT id FROM alert_history WHERE fingerprint = ? AND ended_at IS NULL ORDER BY id DESC LIMIT 1",
            (fp,),
        ).fetchone()
        if row:
            return int(row["id"])
        cur = conn.execute(
            """INSERT INTO alert_history
               (fingerprint, name, severity, host, instance, summary, started_at, ended_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, NULL)""",
            (
                fp,
                alert.get("name", ""),
                alert.get("severity", "info"),
                alert.get("host", ""),
                alert.get("instance", ""),
                alert.get("summary", ""),
                started,
            ),
        )
        return int(cur.lastrowid)


def close_alert(fp: str) -> None:
    with _conn() as conn:
        conn.execute(
            "UPDATE alert_history SET ended_at = ? WHERE fingerprint = ? AND ended_at IS NULL",
            (int(time.time() * 1000), fp),
        )


def list_history(seconds: int, limit: int = 500) -> List[Dict[str, Any]]:
    since = int((time.time() - seconds) * 1000)
    with _conn() as conn:
        rows = conn.execute(
            """SELECT * FROM alert_history
               WHERE started_at >= ? OR ended_at IS NULL OR ended_at >= ?
               ORDER BY started_at DESC LIMIT ?""",
            (since, since, limit),
        ).fetchall()
    items = []
    now = int(time.time() * 1000)
    for row in rows:
        started = int(row["started_at"] or now)
        ended = row["ended_at"]
        items.append(
            {
                "id": row["id"],
                "name": row["name"],
                "severity": row["severity"],
                "host": row["host"],
                "instance": row["instance"],
                "summary": row["summary"],
                "startedAt": started,
                "endedAt": int(ended) if ended else None,
                "duration": max(0, (int(ended) if ended else now) - started),
                "ongoing": ended is None,
            }
        )
    return items


def alert_counts_by_host(seconds: int) -> Dict[str, int]:
    since = int((time.time() - seconds) * 1000)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT host, COUNT(*) AS cnt FROM alert_history WHERE started_at >= ? GROUP BY host",
            (since,),
        ).fetchall()
    return {row["host"]: int(row["cnt"]) for row in rows}


# ---------------------------------------------------------------- 静默

def add_silence(host: str, minutes: int, note: str, username: str) -> Dict[str, Any]:
    now = int(time.time() * 1000)
    expires = now + max(1, minutes) * 60 * 1000
    with _conn() as conn:
        cur = conn.execute(
            """INSERT INTO silences (host, note, minutes, created_by, created_at, expires_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (host, note, minutes, username, now, expires),
        )
        sid = int(cur.lastrowid)
    return {
        "id": sid,
        "host": host,
        "note": note,
        "minutes": minutes,
        "created_by": username,
        "created_at": now,
        "expires_at": expires,
        "active": True,
    }


def list_silences() -> List[Dict[str, Any]]:
    now = int(time.time() * 1000)
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM silences ORDER BY id DESC LIMIT 200").fetchall()
    items = []
    for row in rows:
        items.append(
            {
                "id": row["id"],
                "host": row["host"],
                "note": row["note"],
                "minutes": row["minutes"],
                "created_by": row["created_by"],
                "created_at": row["created_at"],
                "expires_at": row["expires_at"],
                "active": int(row["expires_at"] or 0) > now,
            }
        )
    return items


def delete_silence(sid: int) -> bool:
    with _conn() as conn:
        cur = conn.execute("DELETE FROM silences WHERE id = ?", (sid,))
        return cur.rowcount > 0


def active_silence_hosts() -> List[str]:
    now = int(time.time() * 1000)
    with _conn() as conn:
        rows = conn.execute("SELECT host FROM silences WHERE expires_at > ?", (now,)).fetchall()
    return [row["host"] for row in rows]


def is_silenced(alert: Dict[str, Any]) -> bool:
    now = int(time.time() * 1000)
    host = alert.get("host") or alert.get("instance") or ""
    with _conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM silences WHERE expires_at > ? AND host = ? LIMIT 1", (now, host)
        ).fetchone()
    return bool(row)


def prune_silences() -> None:
    """清掉 7 天前到期的静默记录，避免表膨胀。"""
    cutoff = int((time.time() - 7 * 86400) * 1000)
    with _conn() as conn:
        conn.execute("DELETE FROM silences WHERE expires_at < ?", (cutoff,))


# ---------------------------------------------------------------- 审计

def record_audit(username: str, action: str, target: str, detail: str, ip: str) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT INTO audit (ts, username, action, target, detail, ip) VALUES (?, ?, ?, ?, ?, ?)",
            (int(time.time() * 1000), username, action, target, detail, ip),
        )


def list_audit(limit: int = 200) -> List[Dict[str, Any]]:
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [
        {
            "id": row["id"],
            "ts": row["ts"],
            "username": row["username"],
            "action": row["action"],
            "target": row["target"],
            "detail": row["detail"],
            "ip": row["ip"],
        }
        for row in rows
    ]
