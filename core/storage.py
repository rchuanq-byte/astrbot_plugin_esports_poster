"""SQLite bindings, broadcast deduplication, and credential persistence under StarTools data_dir."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
from typing import Any

from astrbot.api import logger


@dataclass(frozen=True, slots=True)
class PlayerBinding:
    user_id: str
    platform: str
    account_id: str
    display_name: str
    extra: dict[str, Any]
    updated_at: int


@dataclass(frozen=True, slots=True)
class BroadcastGroup:
    group_umo: str
    group_id: str
    enabled: bool
    created_at: int


class EsportsStorage:
    """Thread-safe SQLite repository stored inside AstrBot's canonical plugin data directory."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "esports_poster.db"
        self.renders_dir = self.data_dir / "renders"
        self.renders_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS player_bindings (
                    user_id TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    display_name TEXT NOT NULL DEFAULT '',
                    extra_json TEXT NOT NULL DEFAULT '{}',
                    updated_at INTEGER NOT NULL,
                    PRIMARY KEY (user_id, platform)
                );
                CREATE TABLE IF NOT EXISTS group_members (
                    group_umo TEXT NOT NULL,
                    group_id TEXT NOT NULL DEFAULT '',
                    user_id TEXT NOT NULL,
                    nickname TEXT NOT NULL DEFAULT '',
                    updated_at INTEGER NOT NULL,
                    PRIMARY KEY (group_umo, user_id)
                );
                CREATE TABLE IF NOT EXISTS broadcast_groups (
                    group_umo TEXT PRIMARY KEY,
                    group_id TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS broadcast_dedup (
                    group_umo TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    match_id TEXT NOT NULL,
                    notified_at INTEGER NOT NULL,
                    PRIMARY KEY (group_umo, platform, match_id)
                );
                CREATE TABLE IF NOT EXISTS commentary_prefs (
                    user_id TEXT PRIMARY KEY,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    updated_at INTEGER NOT NULL
                );
                """
            )

    def upsert_binding(
        self,
        user_id: str,
        platform: str,
        account_id: str,
        *,
        display_name: str = "",
        extra: dict[str, Any] | None = None,
    ) -> PlayerBinding:
        uid = str(user_id).strip()
        plat = str(platform).strip().lower()
        aid = str(account_id).strip()
        disp = str(display_name or "").strip()
        extra_dict = dict(extra or {})
        now = int(time.time())
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO player_bindings (user_id, platform, account_id, display_name, extra_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, platform) DO UPDATE SET
                    account_id = excluded.account_id,
                    display_name = excluded.display_name,
                    extra_json = excluded.extra_json,
                    updated_at = excluded.updated_at
                """,
                (uid, plat, aid, disp, json.dumps(extra_dict, ensure_ascii=False), now),
            )
        return PlayerBinding(
            user_id=uid,
            platform=plat,
            account_id=aid,
            display_name=disp,
            extra=extra_dict,
            updated_at=now,
        )

    def get_binding(self, user_id: str, platform: str) -> PlayerBinding | None:
        uid = str(user_id).strip()
        plat = str(platform).strip().lower()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM player_bindings WHERE user_id = ? AND platform = ?",
                (uid, plat),
            ).fetchone()
        return self._row_to_binding(row) if row is not None else None

    def delete_binding(self, user_id: str, platform: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM player_bindings WHERE user_id = ? AND platform = ?",
                (str(user_id).strip(), str(platform).strip().lower()),
            )
            return cur.rowcount > 0

    def register_group_member(
        self,
        group_umo: str,
        group_id: str,
        user_id: str,
        nickname: str = "",
    ) -> None:
        umo = str(group_umo or "").strip()
        gid = str(group_id or "").strip()
        uid = str(user_id or "").strip()
        if not umo or not gid or not uid:
            return
        now = int(time.time())
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO group_members (group_umo, group_id, user_id, nickname, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(group_umo, user_id) DO UPDATE SET
                    group_id = excluded.group_id,
                    nickname = CASE WHEN excluded.nickname != '' THEN excluded.nickname ELSE group_members.nickname END,
                    updated_at = excluded.updated_at
                """,
                (umo, gid, uid, str(nickname or "").strip()[:48], now),
            )

    def list_group_bindings(
        self,
        group_umo: str,
        platform: str,
    ) -> list[tuple[PlayerBinding, str]]:
        umo = str(group_umo or "").strip()
        plat = str(platform or "").strip().lower()
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT b.*, gm.nickname AS member_nickname
                FROM player_bindings b
                INNER JOIN group_members gm ON gm.user_id = b.user_id
                WHERE gm.group_umo = ? AND b.platform = ?
                ORDER BY b.updated_at ASC
                """,
                (umo, plat),
            ).fetchall()
        out: list[tuple[PlayerBinding, str]] = []
        for r in rows:
            out.append((self._row_to_binding(r), str(r["member_nickname"] or "")))
        return out

    def set_broadcast_enabled(
        self,
        group_umo: str,
        group_id: str,
        enabled: bool,
    ) -> None:
        umo = str(group_umo or "").strip()
        gid = str(group_id or "").strip()
        now = int(time.time())
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO broadcast_groups (group_umo, group_id, enabled, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(group_umo) DO UPDATE SET
                    group_id = excluded.group_id,
                    enabled = excluded.enabled
                """,
                (umo, gid, 1 if enabled else 0, now),
            )

    def list_enabled_broadcast_groups(self) -> list[BroadcastGroup]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM broadcast_groups WHERE enabled = 1 ORDER BY created_at ASC"
            ).fetchall()
        return [
            BroadcastGroup(
                group_umo=str(r["group_umo"]),
                group_id=str(r["group_id"]),
                enabled=bool(r["enabled"]),
                created_at=int(r["created_at"]),
            )
            for r in rows
        ]

    def is_match_notified(self, group_umo: str, platform: str, match_id: str) -> bool:
        umo = str(group_umo).strip()
        plat = str(platform).strip().lower()
        mid = str(match_id).strip()
        if not umo or not plat or not mid:
            return True
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM broadcast_dedup WHERE group_umo = ? AND platform = ? AND match_id = ?",
                (umo, plat, mid),
            ).fetchone()
        return row is not None

    def mark_match_notified(
        self,
        group_umo: str,
        platform: str,
        match_ids: tuple[str, ...] | list[str],
    ) -> None:
        umo = str(group_umo).strip()
        plat = str(platform).strip().lower()
        cleaned = [str(m).strip() for m in match_ids if str(m).strip()]
        if not umo or not plat or not cleaned:
            return
        now = int(time.time())
        with self._lock, self._connect() as conn:
            conn.executemany(
                """
                INSERT OR IGNORE INTO broadcast_dedup (group_umo, platform, match_id, notified_at)
                VALUES (?, ?, ?, ?)
                """,
                [(umo, plat, mid, now) for mid in cleaned],
            )
            if len(cleaned) > 0:
                cutoff = now - 30 * 86400
                conn.execute("DELETE FROM broadcast_dedup WHERE notified_at < ?", (cutoff,))

    def is_commentary_enabled(self, user_id: str) -> bool:
        uid = str(user_id or "").strip()
        if not uid:
            return True
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT enabled FROM commentary_prefs WHERE user_id = ?",
                (uid,),
            ).fetchone()
        return True if row is None else bool(row["enabled"])

    def set_commentary_enabled(self, user_id: str, enabled: bool) -> None:
        uid = str(user_id or "").strip()
        if not uid:
            return
        now = int(time.time())
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO commentary_prefs (user_id, enabled, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    enabled = excluded.enabled,
                    updated_at = excluded.updated_at
                """,
                (uid, 1 if enabled else 0, now),
            )

    @staticmethod
    def _row_to_binding(row: sqlite3.Row) -> PlayerBinding:
        try:
            extra = json.loads(str(row["extra_json"] or "{}"))
            if not isinstance(extra, dict):
                extra = {}
        except ValueError:
            extra = {}
        return PlayerBinding(
            user_id=str(row["user_id"]),
            platform=str(row["platform"]),
            account_id=str(row["account_id"]),
            display_name=str(row["display_name"] or ""),
            extra=extra,
            updated_at=int(row["updated_at"]),
        )

    def prune_old_renders(self, max_age_seconds: int = 3600) -> None:
        cutoff = time.time() - max(60, max_age_seconds)
        try:
            for item in self.renders_dir.glob("*.png"):
                try:
                    if item.stat().st_mtime < cutoff:
                        item.unlink(missing_ok=True)
                except OSError:
                    continue
        except OSError as exc:
            logger.debug(f"esports_poster: failed pruning old renders: {exc}")


class JsonCredentialStore:
    """Atomic JSON dictionary store for per-user 掌瓦 QR sessions and WeGame slot cookies."""

    def __init__(self, file_path: Path) -> None:
        self.file_path = Path(file_path)
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _read_all(self) -> dict[str, dict[str, Any]]:
        if not self.file_path.is_file():
            return {}
        try:
            raw = json.loads(self.file_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            logger.warning(f"esports_poster: credential store read fallback ({self.file_path.name}): {exc}")
            return {}
        if not isinstance(raw, dict):
            return {}
        return {str(k): dict(v) for k, v in raw.items() if isinstance(v, dict)}

    def _write_all(self, data: dict[str, dict[str, Any]]) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{self.file_path.name}.",
            suffix=".tmp",
            dir=str(self.file_path.parent),
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
            os.replace(str(tmp_path), str(self.file_path))
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    def get(self, key: str) -> dict[str, Any] | None:
        k = str(key).strip()
        if not k:
            return None
        with self._lock:
            hit = self._read_all().get(k)
            return dict(hit) if hit is not None else None

    def put(self, key: str, payload: dict[str, Any]) -> dict[str, Any]:
        k = str(key).strip()
        with self._lock:
            all_data = self._read_all()
            merged = dict(all_data.get(k) or {})
            merged.update(payload)
            all_data[k] = merged
            self._write_all(all_data)
            return dict(merged)

    def delete(self, key: str) -> bool:
        k = str(key).strip()
        with self._lock:
            all_data = self._read_all()
            if k not in all_data:
                return False
            all_data.pop(k, None)
            self._write_all(all_data)
            return True

    def list_keys(self) -> list[str]:
        with self._lock:
            return list(self._read_all().keys())
