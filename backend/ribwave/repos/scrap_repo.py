"""废组堆。一条带轴只堆一张退票，原因正文把全部判语接在一起。"""

from __future__ import annotations

from ribwave.domain.models import ScrapTicket
from ribwave.repos.base import DeskConnection


class ScrapRepo:
    def count(self, con: DeskConnection) -> int:
        row = con.one("SELECT COUNT(*) AS n FROM reject_pile")
        return int(row["n"]) if row else 0

    def count_by_reason(self, con: DeskConnection) -> dict[str, int]:
        rows = con.all(
            "SELECT reason_code, COUNT(*) AS n FROM reject_pile GROUP BY reason_code"
        )
        return {str(row["reason_code"]): int(row["n"]) for row in rows}

    def pile(
        self,
        con: DeskConnection,
        reel_id: int,
        reason_code: str,
        reason_text: str,
        pi_hex: str,
        hex_body: str,
        piled_at: str,
    ) -> ScrapTicket:
        cur = con.execute(
            """
            INSERT INTO reject_pile(reel_id, reason_code, reason_text, pi_hex, hex_body, piled_at)
            VALUES (?,?,?,?,?,?)
            """,
            (int(reel_id), reason_code, reason_text, pi_hex, hex_body, piled_at),
        )
        row = con.one("SELECT * FROM reject_pile WHERE id = ?", (int(cur.lastrowid),))
        return ScrapTicket.from_mapping(row or {})

    def list_recent(self, con: DeskConnection, limit: int = 80) -> list[ScrapTicket]:
        rows = con.all(
            """
            SELECT p.*, r.reel_no AS reel_no
            FROM reject_pile p
            JOIN incoming_reels r ON r.id = p.reel_id
            ORDER BY p.piled_at DESC, p.id DESC
            LIMIT ?
            """,
            (int(limit),),
        )
        return [ScrapTicket.from_mapping(row) for row in rows]
