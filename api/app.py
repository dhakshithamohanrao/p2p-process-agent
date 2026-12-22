"""The HTTP service behind the app: `python -m api.app`.

It listens on this computer only. Outside visitors reach the Streamlit app, never this service.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agent.cli import load_env
from agent.graph import MAX_QUESTION
from api.service import Refused, Service
from pipeline.build import DATABASE

PORT = 8001
Name = Annotated[str, Field(max_length=100)]


class Question(BaseModel):
    question: Annotated[str, Field(min_length=3, max_length=MAX_QUESTION)]


class Decision(BaseModel):
    approved: bool
    person: Name
    title: Annotated[str, Field(min_length=3, max_length=200)]
    body: Annotated[str, Field(min_length=20, max_length=10_000)]
    comment: Annotated[str, Field(max_length=1_000)] = ""


def without_data() -> FastAPI:
    """Every request explains what is missing, so the pages can show it."""
    app = FastAPI()

    @app.api_route("/{path:path}", methods=["GET", "POST"])
    def missing(path: str):
        raise HTTPException(503, "The database is empty. Build it with `python -m pipeline.build`.")

    return app


def make_app(service: Service | None = None, database: Path = DATABASE) -> FastAPI:
    if service is None and not database.exists():
        return without_data()
    service = service or Service(database)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        async with service.running():
            yield

    app = FastAPI(title="p2p-process-agent", lifespan=lifespan)
    # A web page in the same browser must not reach this service through its own host name.
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )

    async def stream(events: AsyncIterator[dict]) -> StreamingResponse:
        async def lines():
            async for event in events:
                yield json.dumps(event, ensure_ascii=False, default=str) + "\n"

        return StreamingResponse(lines(), media_type="application/x-ndjson")

    @app.exception_handler(Refused)
    async def refused(_, error: Refused):
        from fastapi.responses import JSONResponse

        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.get("/status")
    def status() -> dict:
        return service.status()

    @app.post("/ask")
    async def ask(body: Question):
        try:
            events = await service.ask(body.question.strip())
        except (ImportError, RuntimeError, ValueError) as error:
            if isinstance(error, Refused):
                raise
            raise HTTPException(503, "The language model is not set up correctly.") from error
        return await stream(events)

    @app.post("/examples/{name}")
    async def example(name: str):
        return await stream(await service.example(name))

    @app.get("/proposals")
    def proposals() -> dict:
        return {"waiting": service.store.waiting(), "saved": service.store.proposals()}

    @app.post("/proposals/{thread_id}")
    async def decide(thread_id: str, body: Decision) -> dict:
        return await service.decide(thread_id, **body.model_dump())

    @app.get("/warnings")
    async def warnings(
        monday: Annotated[str | None, Query(pattern=r"^\d{4}-\d\d-\d\d$")] = None,
        method: Literal["rule", "model"] = "rule",
    ) -> dict:
        return await service.warnings(monday, method)

    return app


if __name__ == "__main__":
    import uvicorn

    load_env()
    uvicorn.run(make_app(), host="127.0.0.1", port=PORT)
