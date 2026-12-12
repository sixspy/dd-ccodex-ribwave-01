"""发射台库连接。

每次进入 with 都保证表存在。提交或回滚由退出时决定，
调用方不要在外面再关一次。
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS staff (
    id INTEGER PRIMARY KEY,
    badge TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    pin_hash TEXT NOT NULL,
    desk TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS session_tokens (
    token TEXT PRIMARY KEY,
    staff_id INTEGER NOT NULL,
    badge TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    FOREIGN KEY (staff_id) REFERENCES staff(id)
);

CREATE TABLE IF NOT EXISTS pi_catalog (
    pi_hex TEXT PRIMARY KEY,
    call_name TEXT NOT NULL,
    country_ecc TEXT NOT NULL,
    coverage TEXT NOT NULL,
    site_code TEXT NOT NULL,
    licensed_erp_w INTEGER NOT NULL,
    af_method TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS incoming_reels (
    id INTEGER PRIMARY KEY,
    reel_no TEXT NOT NULL,
    hex_body TEXT NOT NULL,
    note TEXT NOT NULL,
    badge TEXT NOT NULL,
    received_at TEXT NOT NULL,
    verdict TEXT NOT NULL,
    pi_hex TEXT NOT NULL,
    group_label TEXT NOT NULL,
    ps_text TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS on_air_slots (
    id INTEGER PRIMARY KEY,
    reel_id INTEGER NOT NULL,
    pi_hex TEXT NOT NULL,
    group_code TEXT NOT NULL,
    group_type INTEGER NOT NULL,
    version TEXT NOT NULL,
    pty INTEGER NOT NULL,
    pty_name TEXT NOT NULL,
    tp INTEGER NOT NULL,
    ta INTEGER NOT NULL,
    music INTEGER NOT NULL,
    segment_addr INTEGER NOT NULL,
    segment_text TEXT NOT NULL,
    af_codes TEXT NOT NULL,
    af_text TEXT NOT NULL,
    encoder_lane TEXT NOT NULL,
    crc_mode TEXT NOT NULL,
    aired_at TEXT NOT NULL,
    FOREIGN KEY (reel_id) REFERENCES incoming_reels(id)
);

CREATE TABLE IF NOT EXISTS reject_pile (
    id INTEGER PRIMARY KEY,
    reel_id INTEGER NOT NULL,
    reason_code TEXT NOT NULL,
    reason_text TEXT NOT NULL,
    pi_hex TEXT NOT NULL,
    hex_body TEXT NOT NULL,
    piled_at TEXT NOT NULL,
    FOREIGN KEY (reel_id) REFERENCES incoming_reels(id)
);

CREATE TABLE IF NOT EXISTS tx_power (
    id INTEGER PRIMARY KEY,
    site_code TEXT NOT NULL,
    site_name TEXT NOT NULL,
    needle_w INTEGER NOT NULL,
    licensed_w INTEGER NOT NULL,
    reflected_w INTEGER NOT NULL,
    vswr_x100 INTEGER NOT NULL,
    alarm TEXT NOT NULL,
    sampled_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_reels_time ON incoming_reels(received_at);
CREATE INDEX IF NOT EXISTS ix_air_pi ON on_air_slots(pi_hex, aired_at);
CREATE INDEX IF NOT EXISTS ix_session_exp ON session_tokens(expires_at);
CREATE INDEX IF NOT EXISTS ix_power_site ON tx_power(site_code, sampled_at);
CREATE INDEX IF NOT EXISTS ix_scrap_reason ON reject_pile(reason_code);
"""

SCHEMA_VERSION = 1
BUSY_TIMEOUT_MS = 10_000


def row_dict(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


# 每个工作线程按库路径复用一条长连接：逐请求开关连接会在最后一条连接关闭时
# 触发 WAL 检查点与刷盘（实测单笔 close 约 10ms），高频拒播中位耗时会被拖垮。
# 事务边界仍由 DeskConnection 的 with 块 commit/rollback 保证，语义不变。
_CONN_LOCAL = threading.local()


def _thread_connections() -> dict[str, sqlite3.Connection]:
    registry = getattr(_CONN_LOCAL, "by_path", None)
    if registry is None:
        registry = {}
        _CONN_LOCAL.by_path = registry
    return registry


class DeskConnection:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._con: sqlite3.Connection | None = None
        self._reused = False

    def _open(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.path, timeout=BUSY_TIMEOUT_MS / 1000.0)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        # 高频拒播下多个编码器并发推库：给写锁足够的等待，不靠把 500 抛给机房。
        con.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        # WAL 让看板读与废组/带轴写互不阻塞；NORMAL 下 WAL 提交不逐笔刷盘。
        con.execute("PRAGMA journal_mode = WAL")
        con.execute("PRAGMA synchronous = NORMAL")
        version = int(con.execute("PRAGMA user_version").fetchone()[0] or 0)
        if version < SCHEMA_VERSION:
            # 建表只在新库/旧库升级时跑一次；热路径连接不再逐笔执行 DDL。
            con.executescript(SCHEMA)
            con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        return con

    def __enter__(self) -> DeskConnection:
        key = str(self.path)
        registry = _thread_connections()
        con = registry.get(key)
        if con is None:
            con = self._open()
            registry[key] = con
            self._reused = False
        else:
            self._reused = True
        self._con = con
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if self._con is None:
            return False
        try:
            if exc_type is None:
                self._con.commit()
            else:
                self._con.rollback()
        finally:
            # 长连接留在线程本地复用；只解绑本上下文引用，不关闭底层连接。
            self._con = None
        return False

    @property
    def raw(self) -> sqlite3.Connection:
        if self._con is None:
            raise RuntimeError("连接还没打开")
        return self._con

    def execute(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        return self.raw.execute(sql, params)

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        return row_dict(self.execute(sql, params).fetchone())

    def all(self, sql: str, params: tuple = ()) -> list[dict]:
        return [row_dict(row) or {} for row in self.execute(sql, params).fetchall()]
