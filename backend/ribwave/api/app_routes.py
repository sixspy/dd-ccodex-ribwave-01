"""江岸发射台路由。

路径固定在 /api/studio 下：登录、当前值机、带轴、推进、解码、在播、废组、功率、计数。
"""

from __future__ import annotations

import time
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from ribwave.api.deps import require_staff
from ribwave.api.schemas import DecodeBody, LoginBody, PushBody
from ribwave.config import Settings, load_settings
from ribwave.repos.base import DeskConnection
from ribwave.usecases.boot_desk import BootDesk
from ribwave.usecases.faults import DeskFault
from ribwave.usecases.login_staff import LoginStaff
from ribwave.usecases.preview_group import PreviewGroup
from ribwave.usecases.studio_boards import StudioBoards
from ribwave.usecases.submit_reel import SubmitReel


def build_router(settings: Settings):
    from fastapi import APIRouter

    router = APIRouter()
    login = LoginStaff(settings)
    preview = PreviewGroup(settings)
    submit = SubmitReel(settings)
    boards = StudioBoards(settings)

    @router.post("/api/studio/login")
    def studio_login(body: LoginBody) -> dict:
        try:
            return login.sign_in(body.badge, body.pin)
        except DeskFault as exc:
            raise HTTPException(exc.status, exc.text) from exc

    @router.get("/api/studio/me")
    def studio_me(staff: dict = Depends(require_staff)) -> dict:
        return staff

    @router.get("/api/studio/reels")
    def studio_reels(
        staff: dict = Depends(require_staff),
        limit: int = Query(80, ge=1, le=5000),
    ) -> list:
        del staff
        return boards.reel_timeline(limit)

    @router.post("/api/studio/push")
    def studio_push(body: PushBody, staff: dict = Depends(require_staff)) -> dict:
        try:
            return submit.push(staff["badge"], body.reel_no, body.hex_body, body.note)
        except DeskFault as exc:
            raise HTTPException(exc.status, exc.text) from exc

    @router.post("/api/studio/decode")
    def studio_decode(body: DecodeBody, staff: dict = Depends(require_staff)) -> dict:
        del staff
        with DeskConnection(settings.db_path) as con:
            return preview.run(con, body.hex_body)

    @router.get("/api/studio/on-air")
    def studio_on_air(
        staff: dict = Depends(require_staff),
        limit: int = Query(120, ge=1, le=5000),
    ) -> list:
        del staff
        return boards.on_air(limit)

    @router.get("/api/studio/scrap")
    def studio_scrap(
        staff: dict = Depends(require_staff),
        limit: int = Query(80, ge=1, le=5000),
    ) -> list:
        del staff
        return boards.scrap_pile(limit)

    @router.get("/api/studio/power")
    def studio_power(staff: dict = Depends(require_staff)) -> list:
        del staff
        return boards.power_needles()

    @router.get("/api/studio/stats")
    def studio_stats(staff: dict = Depends(require_staff)) -> dict:
        del staff
        return boards.stats()

    return router


def create_app() -> FastAPI:
    settings = load_settings()
    BootDesk(settings).ensure()
    app = FastAPI(title="江岸发射台")
    app.state.settings = settings
    app.add_middleware(TimingHeaderMiddleware)
    app.include_router(build_router(settings))
    _mount_page(app, settings.static_dir)
    return app


class TimingHeaderMiddleware:
    """纯 ASGI 计时头：X-RibWave-Ms 记录服务端处理墙钟，不给高频拒播路径
    引入 BaseHTTPMiddleware 的流式通道开销。"""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()

        async def send_wrapper(message) -> None:
            if message.get("type") == "http.response.start":
                elapsed = f"{(time.perf_counter() - started) * 1000:.2f}".encode("ascii")
                message.setdefault("headers", []).append((b"x-ribwave-ms", elapsed))
            await send(message)

        await self.app(scope, receive, send_wrapper)


def _mount_page(app: FastAPI, static_dir: Path) -> None:
    assets = static_dir / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/")
    def index() -> FileResponse:
        page = static_dir / "index.html"
        if not page.is_file():
            raise HTTPException(404, "页面还没放上来")
        return FileResponse(page)
