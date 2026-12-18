import os
import sqlite3
import time
from contextlib import closing, asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from agent.core import ask, SCHEMAS
from agent.db import connect
from agent.llm import LocalLLM
from .logging_conf import emit
from .release import load
from .schemas import AskRequest, AskResponse

KNOWN = {s["function"]["name"] for s in SCHEMAS}


def create_app(chat=None, db_path=None):
    manifest, spec = load()
    path = db_path or os.getenv("SHOP_DB", "shop-service.db")
    timeout = float(os.getenv("LLM_TIMEOUT", "45"))
    if timeout <= 0:
        raise ValueError("LLM_TIMEOUT must be positive")

    @asynccontextmanager
    async def lifespan(app):
        with closing(connect(path)) as db:
            db.execute("SELECT id FROM orders LIMIT 1")
        yield

    api = FastAPI(title="Поддержка магазина курсов", version=manifest["version"], lifespan=lifespan)

    def error(request, status, detail):
        return JSONResponse(
            status_code=status, content=dict(detail=detail, request_id=request.state.key)
        )

    @api.middleware("http")
    async def observe(request: Request, call_next):
        request.state.key = uuid4().hex
        start = time.monotonic()
        try:
            response = await call_next(request)
        except Exception:
            response = error(request, 500, "Внутренняя ошибка сервиса")
        response.headers["X-Request-ID"] = request.state.key
        route = request.scope.get("route")
        emit(
            request.state.key,
            manifest["version"],
            response.status_code,
            round((time.monotonic() - start) * 1000, 2),
            route=getattr(route, "path", "unknown"),
            registry_version=manifest["registry_version"],
            **getattr(request.state, "stats", {}),
        )
        return response

    @api.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return error(request, 422, "Проверьте email и сообщение (1–4000 символов)")

    @api.get("/health")
    def health():
        return {"status": "ok"}

    @api.get("/version")
    def version():
        return manifest

    @api.post("/ask", response_model=AskResponse)
    def answer(payload: AskRequest, request: Request):
        model = chat if chat is not None else LocalLLM(model=spec["model"], timeout=timeout)

        def invoke(messages, tools):
            try:
                return model(messages, tools)
            except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
                raise ConnectionError from exc

        try:
            with closing(connect(path)) as db:
                result = ask(
                    db,
                    invoke,
                    payload.message,
                    payload.email,
                    today=spec["today"],
                    prompt=spec["prompt"],
                )
        except ConnectionError:
            return error(
                request,
                503,
                "Модель недоступна. Перед повтором операции проверьте состояние заказа.",
            )
        except sqlite3.OperationalError:
            return error(request, 503, "База временно недоступна")
        request.state.stats = dict(
            steps=result["steps"],
            tokens=result["tokens"],
            limited=result["limited"],
            tools=[t if t in KNOWN else "unknown" for t in result["trace"]],
        )
        return AskResponse(
            request_id=request.state.key,
            version=spec["version"],
            **{k: result[k] for k in ("answer", "steps", "tokens", "seconds", "limited")},
        )

    return api


app = create_app()
