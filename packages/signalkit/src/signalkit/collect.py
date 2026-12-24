"""Run collectors by name: refresh their saved files, and describe the columns they give."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from datetime import date
from pathlib import Path

import pandas as pd

from signalkit import base

# A source needs about this much saved history before ideas can be tested on it.
MIN_HISTORY_DAYS = 180


def collect(
    names: list[str],
    collectors: Mapping[str, base.Collector],
    symbols: list[str],
    root: Path = Path("."),
    start: date = date(2018, 1, 1),
) -> list[str]:
    """Refresh each named source's file. Returns a line per source on what happened."""
    lines = []
    for name in names:
        collector = collectors.get(name)
        if collector is None:
            lines.append(f"{name}: no such collector, skipped")
            continue
        try:
            rows = collector.fetch(start, date.today(), symbols)
        except Exception as exc:  # keep yesterday's file if a source is down
            lines.append(f"{name}: download failed, kept the saved data ({str(exc)[:120]})")
            continue
        rows = base.merge(base.load_raw(name, root), rows)
        base.save(name, rows, root)
        lines.append(f"{name}: {len(rows)} rows saved")
        lines += [f"{name}: note: {err}" for err in getattr(collector, "errors", [])]
    return lines


def has_enough_history(name: str, root: Path = Path("."), days: int = MIN_HISTORY_DAYS) -> bool:
    rows = base.load_raw(name, root)
    if rows.empty:
        return False
    span = pd.to_datetime(rows["date"]).max() - pd.to_datetime(rows["date"]).min()
    return span.days >= days


def describe(
    names: list[str],
    collectors: Mapping[str, base.Collector],
    root: Path = Path("."),
    still_collecting: Collection[str] = (),
) -> list[str]:
    """One line per column these sources give, for a person or a prompt. A source in
    `still_collecting` is left out until it has enough history."""
    lines = []
    for name in names:
        collector = collectors.get(name)
        if collector is None or (name in still_collecting and not has_enough_history(name, root)):
            continue
        for field, meaning in collector.fields.items():
            lines.append(f"sig_{name}_{field}: {meaning} ({collector.description})")
    return lines
