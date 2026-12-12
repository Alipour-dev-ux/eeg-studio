"""Fast, Qt-independent table backend (numpy arrays): vectorised sort and filter, lazy text formatting.

A Qt model reads cells one at a time; going through pandas `.iat` for every cell, and re-sorting through a
Python-level proxy, is what made big result tables freeze. Here each column is a numpy array and sorting /
filtering are single vectorised operations.
"""
from __future__ import annotations

from typing import List, Optional, Sequence

import numpy as np


class TableData:
    def __init__(self, columns: Sequence[str], arrays: Sequence[np.ndarray]):
        if len(columns) != len(arrays):
            raise ValueError("columns and arrays must have the same length")
        self.columns: List[str] = list(columns)
        self._arrays = [np.asarray(a) for a in arrays]
        self.n_base = len(self._arrays[0]) if self._arrays else 0
        self._numeric = [a.dtype.kind in "fiub" for a in self._arrays]
        self._lower: dict[int, np.ndarray] = {}
        self._filtered = np.arange(self.n_base)        # base indices passing the filter
        self._order = self._filtered                   # filtered + sorted
        self._query = ""
        self._sort: Optional[tuple[int, bool]] = None

    @classmethod
    def from_dataframe(cls, df) -> "TableData":
        cols = list(df.columns)
        arrays = []
        for c in cols:
            a = df[c].to_numpy()
            if a.dtype == object:
                a = a.astype(str)
            arrays.append(a)
        return cls(cols, arrays)

    # ── shape / access ────────────────────────────────────────────
    @property
    def n_rows(self) -> int:
        return len(self._order)

    @property
    def n_cols(self) -> int:
        return len(self.columns)

    def is_numeric(self, col: int) -> bool:
        return self._numeric[col]

    def value(self, row: int, col: int):
        return self._arrays[col][self._order[row]]

    def text(self, row: int, col: int) -> str:
        v = self._arrays[col][self._order[row]]
        if self._numeric[col]:
            if isinstance(v, (np.floating, float)):
                return "" if np.isnan(v) else f"{v:.6g}"
            return str(v)
        return str(v)

    # ── filter / sort ─────────────────────────────────────────────
    def _text_columns(self) -> List[int]:
        return [i for i, num in enumerate(self._numeric) if not num]

    def set_filter(self, query: str) -> None:
        """Keep rows where any text column (subject, channel, …) contains `query` (case-insensitive)."""
        q = (query or "").strip().lower()
        self._query = q
        if not q:
            self._filtered = np.arange(self.n_base)
        else:
            mask = np.zeros(self.n_base, dtype=bool)
            for c in self._text_columns():
                if c not in self._lower:
                    self._lower[c] = np.char.lower(self._arrays[c].astype(str))
                mask |= np.char.find(self._lower[c], q) >= 0
            self._filtered = np.flatnonzero(mask)
        self._apply_sort()

    def sort(self, col: int, ascending: bool = True) -> None:
        self._sort = (col, ascending)
        self._apply_sort()

    def clear_sort(self) -> None:
        self._sort = None
        self._apply_sort()

    def _apply_sort(self) -> None:
        idx = self._filtered
        if self._sort is None or len(idx) == 0:
            self._order = idx
            return
        col, asc = self._sort
        arr = self._arrays[col][idx]
        if self._numeric[col] and arr.dtype.kind == "f":
            nan = np.isnan(arr)
            good = np.flatnonzero(~nan)
            order = good[np.argsort(arr[good], kind="stable")]
            if not asc:
                order = order[::-1]
            order = np.concatenate([order, np.flatnonzero(nan)])      # NaN always last
        else:
            order = np.argsort(arr, kind="stable")
            if not asc:
                order = order[::-1]
        self._order = idx[order]

    # ── export of the current view (for plots / copies) ───────────
    def column_values(self, col: int) -> np.ndarray:
        return self._arrays[col][self._order]
