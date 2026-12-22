"""How the pages talk to the service. Errors become one exception with a readable message."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from typing import Any

import httpx

URL = os.environ.get("P2P_API", "http://127.0.0.1:8001")
DOWN = "The agent service is not running. Start it with `uv run python -m api.app`."


class ServiceError(RuntimeError):
    """Something the user should read."""


def _check(response: httpx.Response) -> None:
    if response.is_success:
        return
    response.read()
    try:
        detail = response.json()["detail"]
    except (ValueError, KeyError, TypeError):
        detail = None
    if isinstance(detail, list):  # FastAPI's list of invalid fields
        detail = "; ".join(f"{item['loc'][-1]}: {item['msg']}" for item in detail)
    raise ServiceError(detail or f"The service answered with an error ({response.status_code}).")


def call(method: str, path: str, **options: Any) -> Any:
    try:
        response = httpx.request(method, URL + path, timeout=60, **options)
    except httpx.TransportError as error:
        raise ServiceError(DOWN) from error
    _check(response)
    return response.json()


def events(path: str, **options: Any) -> Iterator[dict]:
    """The agent's steps, one after another. A language model can need minutes for one step."""
    try:
        with httpx.stream("POST", URL + path, timeout=httpx.Timeout(10, read=300), **options) as r:
            _check(r)
            for line in r.iter_lines():
                if line:
                    yield json.loads(line)
    except httpx.TransportError as error:
        raise ServiceError(DOWN) from error
