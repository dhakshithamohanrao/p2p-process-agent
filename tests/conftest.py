from __future__ import annotations

import duckdb
import pytest

from pipeline.build import DATABASE, LIMITS, build
from tests.mini_log import write_log


@pytest.fixture(scope="session")
def mini_db_path(tmp_path_factory):
    folder = tmp_path_factory.mktemp("mini")
    path = folder / "mini.duckdb"
    build(write_log(folder / "mini.xes"), path, workers=1)
    return path


@pytest.fixture(scope="session")
def mini_db(mini_db_path):
    with duckdb.connect(str(mini_db_path), read_only=True, config=LIMITS) as db:
        yield db


@pytest.fixture(scope="session")
def full_db():
    if not DATABASE.exists():
        pytest.skip("the real database is not built on this machine")
    with duckdb.connect(str(DATABASE), read_only=True, config=LIMITS) as db:
        yield db
