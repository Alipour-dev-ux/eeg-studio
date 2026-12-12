"""Environment checks that report the real import error and the command that fixes it."""
from __future__ import annotations

import importlib
import sys

PIP_NAMES = {"mne_connectivity": "mne-connectivity", "sklearn": "scikit-learn", "mne": "mne",
             "networkx": "networkx", "statsmodels": "statsmodels", "specparam": "specparam"}


def try_import(name: str):
    """Return (version or 'ok', None) on success, (None, 'ErrorType: message') on failure."""
    try:
        mod = importlib.import_module(name)
        return getattr(mod, "__version__", "ok"), None
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {e}"


def required_modules(cfg) -> list[str]:
    need = ["mne"]
    if any(k.endswith("_mne") for k in cfg.enabled_connectivity):
        need.append("mne_connectivity")
    if cfg.enabled_graph:
        need.append("networkx")
    if "specparam" in cfg.enabled_single:
        need.append("specparam")
    return need


def pip_hint(names) -> str:
    if getattr(sys, "frozen", False):
        return ("this is the packaged .exe, which cannot install packages. Rebuild it with build_exe.bat "
                "(the build collects every MNE submodule), or start the app with run_app.bat instead.")
    pkgs = " ".join(PIP_NAMES.get(n, n) for n in names)
    return f'"{sys.executable}" -m pip install --upgrade {pkgs}'


def problems(cfg) -> list[str]:
    """Human-readable problems for the modules this configuration needs (empty list = all fine)."""
    out, bad = [], []
    for n in required_modules(cfg):
        _, err = try_import(n)
        if err:
            bad.append(n)
            out.append(f"{n}: {err}")
    if bad:
        out.append("Fix (run in a command prompt):  " + pip_hint(bad))
    return out
