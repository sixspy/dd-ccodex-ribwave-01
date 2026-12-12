"""会话存在 session_tokens 表里。进程重启后令牌还在，过期行在签发和解析时清掉。"""

from __future__ import annotations

import secrets
from pathlib import Path

from ribwave.config import expires_at, isoformat, utc_now
from ribwave.repos.base import DeskConnection


class SessionStore:
    def purge(self, con: DeskConnection, now_text: str | None = None) -> None:
        moment = now_text or isoformat(utc_now())
        con.execute("DELETE FROM session_tokens WHERE expires_at <= ?", (moment,))

    def issue(self, con: DeskConnection, staff_id: int, badge: str, hours: int) -> str:
        self.purge(con)
        token = secrets.token_urlsafe(24)
        issued = isoformat(utc_now())
        con.execute(
            """
            INSERT INTO session_tokens(token, staff_id, badge, issued_at, expires_at)
            VALUES (?,?,?,?,?)
            """,
            (token, int(staff_id), badge, issued, expires_at(hours)),
        )
        return token

    def resolve(self, path: Path, token: str) -> dict | None:
        if not token:
            return None
        # 鉴权是高频只读路径：过期判定直接放进 SQL，不再每次请求都做一次
        # DELETE 写事务（压测时那条 purge 写锁曾把并发鉴权顶成 database is locked）。
        moment = isoformat(utc_now())
        with DeskConnection(path) as con:
            row = con.one(
                """
                SELECT s.token, s.badge, s.expires_at, f.display_name, f.desk, f.id AS staff_id
                FROM session_tokens s
                JOIN staff f ON f.id = s.staff_id
                WHERE s.token = ? AND s.expires_at > ?
                """,
                (token, moment),
            )
            return row
