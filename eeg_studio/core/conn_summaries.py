"""Optional regional summaries of the connectivity matrices (1.16.0, off by default).

Added columns only; the whole-head mean and every existing value are unchanged. For each undirected method M:
  M_frontal            mean over pairs of two frontal channels (Fp, AF, F)
  M_fronto_parietal    mean over pairs of one frontal and one parietal (P) channel
  M_interhemispheric   mean over homologous left/right pairs (F3-F4, C3-C4, ...: odd n with n+1)
  M_max                largest single pair
A column is NaN when the recording has no channel pair of that kind. Regions follow 10-20 channel names.
"""
from __future__ import annotations

import re
from typing import Dict, List

import numpy as np

SUFFIXES = ("_frontal", "_fronto_parietal", "_interhemispheric", "_max")
_DIRECTED = {"PDC", "DTF", "STE"}                        # row/column order carries direction: not summarised here
_NAME = re.compile(r"^([A-Za-z]+?)(\d+|[zZ])$")


def _split(name: str):
    m = _NAME.match(str(name).strip())
    return (m.group(1).upper(), m.group(2).lower()) if m else ("", "")


def regions(channels: List[str]) -> Dict[str, list]:
    parts = [_split(c) for c in channels]
    frontal = [i for i, (p, _n) in enumerate(parts) if p in ("FP", "AF", "F")]
    parietal = [i for i, (p, _n) in enumerate(parts) if p == "P"]
    where = {pn: i for i, pn in enumerate(parts) if pn[0]}
    pairs = [(i, where[(p, str(int(n) + 1))]) for i, (p, n) in enumerate(parts)
             if p and n.isdigit() and int(n) % 2 == 1 and (p, str(int(n) + 1)) in where]
    return {"frontal": [(i, j) for k, i in enumerate(frontal) for j in frontal[k + 1:]],
            "fronto_parietal": [(i, j) for i in frontal for j in parietal],
            "interhemispheric": pairs}


def summarise(mats: Dict[str, np.ndarray], channels: List[str]) -> Dict[str, float]:
    reg = regions(channels)
    out: Dict[str, float] = {}
    for key, m in mats.items():
        if key in _DIRECTED or m.shape != (len(channels), len(channels)):
            continue
        for name, pairs in reg.items():
            v = np.array([m[i, j] if m[i, j] != 0 else m[j, i] for i, j in pairs], dtype=float)
            v = v[np.isfinite(v)]
            out[f"{key}_{name}"] = float(v.mean()) if v.size else float("nan")
        off = m[~np.eye(len(channels), dtype=bool)]
        off = off[np.isfinite(off)]
        out[f"{key}_max"] = float(off.max()) if off.size else float("nan")
    return out
