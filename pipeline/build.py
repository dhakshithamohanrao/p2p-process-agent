"""One command from nothing to the finished database: `uv run python -m pipeline.build`."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import duckdb

from data.download import TARGET, download
from pipeline.checks import fingerprint, published_checks, rule_checks
from pipeline.xes_to_parquet import PIECE, convert

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "data" / "work"
DATABASE = WORK / "p2p.duckdb"
MODEL = Path(__file__).with_name("model.sql")
# Enough for 1.6 million events, and it still works while other programs fill the memory.
LIMITS = {"memory_limit": "1GB", "threads": 2}


def load(parquet: Path, database: Path) -> None:
    """Build into a new file and swap it in, so a failed run never leaves half a database."""
    fresh = database.with_suffix(".new")
    fresh.unlink(missing_ok=True)
    spill = database.parent / "spill"  # beside the database, never on the system drive
    with duckdb.connect(str(fresh), config=LIMITS | {"temp_directory": str(spill)}) as db:
        for name in ("event", "item"):
            files = [p.as_posix() for p in sorted(parquet.glob(f"{name}s_*.parquet"))]
            db.execute(f"SET VARIABLE {name}_files = $files", {"files": files})
        db.execute(MODEL.read_text(encoding="utf-8"))
    fresh.replace(database)


def build(source: Path, database: Path, workers: int | None = None, piece: int = PIECE) -> None:
    database.parent.mkdir(parents=True, exist_ok=True)
    parquet = database.parent / f"{database.stem}_parquet"
    items, events = convert(source, parquet, workers, piece)
    print(f"read {items:,} items and {events:,} events")
    load(parquet, database)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DATABASE)
    parser.add_argument("--workers", type=int, help="parser processes, about 300 MB each")
    args = parser.parse_args()
    started = time.perf_counter()
    build(download(TARGET), args.database, args.workers)
    with duckdb.connect(str(args.database), read_only=True, config=LIMITS) as db:
        checks = published_checks(db) + rule_checks(db)
        for check in checks:
            mark = "ok  " if check.ok else "FAIL"
            print(f"{mark} {check.name}: {check.found:,} (expected {check.expected:,})")
        for table, value in fingerprint(db).items():
            print(f"fingerprint {table}: {value}")
    print(f"finished in {time.perf_counter() - started:.0f} s: {args.database}")
    return 0 if all(check.ok for check in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
