"""Stream the XES log into Parquet.

The file is cut at `<trace>` boundaries into fixed-size pieces, and each piece is parsed in its
own process. The cuts depend only on the file, never on the number of processes, so the output
is the same on every machine.
"""

from __future__ import annotations

import os
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from lxml import etree

PIECE = 32 << 20
TRACE = b"<trace>"
LOCAL_ZONE = "Europe/Amsterdam"

TRACE_FIELDS = {
    "concept:name": "item_id",
    "Purchasing Document": "order_id",
    "Item": "item_no",
    "Vendor": "vendor",
    "Name": "vendor_name",
    "Company": "company",
    "Item Category": "category",
    "Item Type": "item_type",
    "Document Type": "document_type",
    "Purch. Doc. Category name": "document_category",
    "Spend area text": "spend_area",
    "Sub spend area text": "sub_spend_area",
    "Spend classification text": "spend_class",
    "Source": "source",
    "GR-Based Inv. Verif.": "gr_based_invoice",
    "Goods Receipt": "goods_receipt",
}
BOOLEANS = {"gr_based_invoice", "goods_receipt"}


def piece_bounds(path: Path, piece: int = PIECE) -> list[tuple[int, int]]:
    """Byte ranges that each start at a `<trace>` and together hold every trace once."""
    size = path.stat().st_size
    starts = []
    with path.open("rb") as handle:
        for offset in range(0, size, piece):
            position, tail = offset, b""
            handle.seek(offset)
            while block := handle.read(1 << 16):
                found = (tail + block).find(TRACE)
                if found >= 0:
                    starts.append(position - len(tail) + found)
                    break
                position += len(block)
                tail = block[-(len(TRACE) - 1) :]
    starts = sorted(set(starts))
    return list(zip(starts, [*starts[1:], size], strict=True))


def _parse(path: Path, start: int, end: int) -> tuple[list[dict], dict[str, list]]:
    with path.open("rb") as handle:
        handle.seek(start)
        body = handle.read(end - start)
    closing = body.rfind(b"</trace>") + len(b"</trace>")
    root = etree.fromstring(b"<log>" + body[:closing] + b"</log>")
    items: list[dict] = []
    events: dict[str, list] = {
        k: [] for k in ("item_id", "position", "activity", "time", "user", "net_worth")
    }
    for trace in root:
        item: dict = dict.fromkeys(TRACE_FIELDS.values())
        rows = []
        for node in trace:
            if node.tag == "event":
                rows.append({child.get("key"): child.get("value") for child in node})
                continue
            name = TRACE_FIELDS.get(node.get("key"))
            if name:
                value = node.get("value")
                item[name] = value == "true" if name in BOOLEANS else value
        items.append(item)
        for position, row in enumerate(rows, start=1):
            events["item_id"].append(item["item_id"])
            events["position"].append(position)
            events["activity"].append(row["concept:name"])
            events["time"].append(row["time:timestamp"])
            events["user"].append(row["org:resource"])
            events["net_worth"].append(float(row["Cumulative net worth (EUR)"]))
    return items, events


def convert_piece(path: Path, start: int, end: int, number: int, out: Path) -> tuple[int, int]:
    items, events = _parse(path, start, end)
    frame = pd.DataFrame(events)
    utc = pd.to_datetime(frame.pop("time"), utc=True, format="ISO8601").dt.as_unit("ms")
    frame["time_utc"] = utc.dt.tz_localize(None)
    # Weekdays and "23:59" only make sense on the company's own clock.
    frame["time_local"] = utc.dt.tz_convert(LOCAL_ZONE).dt.tz_localize(None)
    pq.write_table(pa.Table.from_pylist(items), out / f"items_{number:03d}.parquet")
    pq.write_table(
        pa.Table.from_pandas(frame, preserve_index=False), out / f"events_{number:03d}.parquet"
    )
    return len(items), len(frame)


def convert(path: Path, out: Path, workers: int | None = None, piece: int = PIECE):
    """Convert the whole log and return (items, events)."""
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    bounds = piece_bounds(path, piece)
    # Leave room for the rest of the computer, and cap memory at a few hundred MB per process.
    workers = workers or max(1, min(4, (os.cpu_count() or 2) // 2))
    n = len(bounds)
    if workers == 1 or n == 1:
        counts = [convert_piece(path, a, b, i, out) for i, (a, b) in enumerate(bounds)]
    else:
        with ProcessPoolExecutor(workers) as pool:
            starts, ends = zip(*bounds, strict=True)
            counts = list(pool.map(convert_piece, [path] * n, starts, ends, range(n), [out] * n))
    return sum(c[0] for c in counts), sum(c[1] for c in counts)
