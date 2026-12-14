"""EEG Studio Feature Extraction. The version is shared by the whole suite and read from version.json (fallback below)."""
import json as _json
from pathlib import Path as _P


def _suite_version(default="1.14.0"):
    for up in range(1, 5):
        try:
            p = _P(__file__).resolve().parents[up] / "version.json"
            if p.is_file():
                v = str(_json.loads(p.read_text(encoding="utf-8-sig")).get("version", "")).strip()
                if v:
                    return v
        except Exception:
            pass
    return default


__version__ = _suite_version()
