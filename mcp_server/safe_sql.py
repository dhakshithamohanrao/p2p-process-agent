"""Read-only SQL for questions no other tool covers.

Two locks: DuckDB itself is read-only with its settings locked, and the parsed query may only be one
SELECT on the four process tables. User IDs are not visible here at all.
"""

from __future__ import annotations

import threading
from pathlib import Path

import duckdb
import sqlglot
from sqlglot import exp

TABLES = {"events", "items", "milestones", "actions"}
HIDDEN = {"events": "user_id", "actions": "user_id"}
MAX_ROWS = 50
MAX_LENGTH = 4_000
TIME_LIMIT = 10.0
# Anything that writes, changes settings or talks to the outside. Everything else must be a query.
FORBIDDEN = (exp.Command, exp.DDL, exp.DML, exp.Into, exp.Set, exp.Pragma, exp.Attach, exp.Copy)


class UnsafeQuery(ValueError):
    """The query is refused before it reaches the database."""


# One query at a time. A cursor would be a new connection, which cannot see the views below and
# would read the real tables with their user IDs.
_ONE_QUERY = threading.Lock()


def lock(db: duckdb.DuckDBPyConnection) -> None:
    """Close the database to files, the network and new settings. It cannot be undone."""
    if not db.execute("SELECT current_setting('lock_configuration')").fetchone()[0]:
        db.execute("SET enable_external_access = false")
        db.execute("SET lock_configuration = true")


def connect(database: Path, limits: dict) -> duckdb.DuckDBPyConnection:
    """A connection on which the four tables carry no user IDs and nothing can be unlocked."""
    db = duckdb.connect(str(database), read_only=True, config=limits)
    catalog = db.execute("SELECT current_database()").fetchone()[0]
    for table in sorted(TABLES):
        hide = f"EXCLUDE ({HIDDEN[table]})" if table in HIDDEN else ""
        db.execute(f'CREATE TEMP VIEW {table} AS SELECT * {hide} FROM "{catalog}".main.{table}')  # noqa: S608
    lock(db)
    return db


def check(sql: str) -> str:
    """Return the query with a row limit, or refuse it."""
    if len(sql) > MAX_LENGTH:
        raise UnsafeQuery(f"the query is longer than {MAX_LENGTH} characters")
    try:
        statements = [s for s in sqlglot.parse(sql, dialect="duckdb") if s is not None]
    except sqlglot.errors.SqlglotError as error:
        raise UnsafeQuery("the query could not be read as SQL") from error
    if len(statements) != 1:
        raise UnsafeQuery("send exactly one SELECT statement")
    tree = statements[0]
    if not isinstance(tree, exp.Query) or tree.find(*FORBIDDEN):
        raise UnsafeQuery("only SELECT is allowed")
    names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise UnsafeQuery("table functions are not allowed")
        if table.db or table.catalog or table.name.lower() not in TABLES | names:
            raise UnsafeQuery(f"unknown table {table.sql()!r}, use {sorted(TABLES)}")
    for name in ("user_id", "users"):
        if any(column.name.lower() == name for column in tree.find_all(exp.Column)):
            raise UnsafeQuery("user IDs are never shown")
    inner = tree.sql(dialect="duckdb")
    return f"SELECT * FROM ({inner}) AS answer LIMIT {MAX_ROWS + 1}"  # noqa: S608


def run(db: duckdb.DuckDBPyConnection, sql: str, time_limit: float = TIME_LIMIT) -> dict:
    query = check(sql)
    with _ONE_QUERY:
        timer = threading.Timer(time_limit, db.interrupt)
        timer.start()
        try:
            db.execute(query)
            columns = [column[0] for column in db.description]
            rows = db.fetchall()
        except (
            duckdb.BinderException,
            duckdb.CatalogException,
            duckdb.ConversionException,
        ) as error:
            # The first line names the wrong column or type, which the agent needs for its repair.
            raise UnsafeQuery(str(error).splitlines()[0]) from error
        except duckdb.InterruptException as error:
            raise UnsafeQuery(f"the query took longer than {time_limit:.0f} seconds") from error
        finally:
            timer.cancel()
    return {
        "rows": [dict(zip(columns, row, strict=True)) for row in rows[:MAX_ROWS]],
        "n_rows": min(len(rows), MAX_ROWS),
        "cut_off": len(rows) > MAX_ROWS,
    }
