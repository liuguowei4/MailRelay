import asyncio
import os
import secrets
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from api.routes import routes
from config import ROOT, VERSION, Settings
from config.secrets import Vault
from engine.worker import Worker
from storage import Conflict, NotFound, Store

LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings.load()
    published_host = cfg.host if cfg.desktop else os.getenv("PUBLISHED_HOST", cfg.host)
    if not cfg.admin_token and published_host not in LOCAL_HOSTS:
        raise RuntimeError("监听非本地地址前，请在 .env 中配置 ADMIN_TOKEN")
    cfg.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    store = Store(cfg.data_dir / "mailrelay.sqlite3")
    accounts = store.accounts()
    vault = Vault(cfg, bool(accounts))
    for account in accounts:
        vault.decrypt(account["password_encrypted"])
    worker = Worker(store, vault, cfg)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        task = asyncio.create_task(worker.run())
        try:
            yield
        finally:
            worker.stop()
            await task

    app = FastAPI(title="MailRelay", version=VERSION, docs_url=None, redoc_url=None,
                  openapi_url="/api/openapi.json", lifespan=lifespan)
    app.state.worker = worker

    @app.middleware("http")
    async def protect(request: Request, call_next: Callable) -> Response:
        headers = request.headers
        if not cfg.admin_token and request.url.hostname not in LOCAL_HOSTS:
            return JSONResponse({"detail": "仅允许本机访问"}, status_code=403)
        if request.url.path.startswith("/api/"):
            if cfg.admin_token and not secrets.compare_digest(
                headers.get("authorization", "").encode(), f"Bearer {cfg.admin_token}".encode()
            ):
                return JSONResponse({"detail": "请提供管理令牌"}, status_code=401)
            if request.method != "GET":
                if headers.get("sec-fetch-site", "same-origin") not in {"same-origin", "none"}:
                    return JSONResponse({"detail": "拒绝跨站请求"}, status_code=403)
                if headers.get("origin") not in (None, f"{request.url.scheme}://{request.url.netloc}"):
                    return JSONResponse({"detail": "来源与当前站点不一致"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; base-uri 'none'; object-src 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Do not echo FastAPI's default 'input' field, which can include credentials.
        error = exc.errors()[0]
        detail = error["msg"].removeprefix("Value error, ")
        if detail.isascii():
            detail = f"请检查输入字段 {error['loc'][-1]}"
        return JSONResponse({"detail": detail}, status_code=422)

    @app.exception_handler(Conflict)
    @app.exception_handler(NotFound)
    async def db_error(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=404 if isinstance(exc, NotFound) else 409)

    app.include_router(routes(worker))
    app.mount("/", StaticFiles(directory=ROOT / "static", html=True))
    return app


if __name__ == "__main__":
    config = Settings.load()
    uvicorn.run(create_app(config), host=config.host, port=config.port, access_log=False)
