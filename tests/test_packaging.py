"""Packaging checks that need no network: pyproject metadata, entry points, version consistency."""
import importlib
import json
import os
import re
import tomllib

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _pp():
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as fh:
        return tomllib.load(fh)


def _reqs(name):
    out = []
    for line in open(os.path.join(ROOT, name), encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith(("#", "-r")):
            out.append(line.lower())
    return out


def test_core_dependencies_match_requirements_txt():
    deps = {re.split(r"[<>=!\[ ]", d, 1)[0].lower() for d in _pp()["project"]["dependencies"]}
    want = {r.split("=")[0].lower() for r in _reqs("requirements.txt")} - {"pyside6"}
    assert deps == want
    assert "pyside6" in {d.lower() for d in _pp()["project"]["optional-dependencies"]["gui"]}


def test_optional_extra_matches_requirements_optional():
    extra = {d.lower() for d in _pp()["project"]["optional-dependencies"]["optional"]}
    assert extra == set(_reqs("requirements-optional.txt"))


def test_entry_points_resolve():
    proj = _pp()["project"]
    targets = list(proj["scripts"].values()) + list(proj["gui-scripts"].values())
    assert len(targets) == 2
    for t in targets:
        mod, func = t.split(":")
        assert callable(getattr(importlib.import_module(mod), func))


def test_version_fallback_equals_version_json():
    ver = json.load(open(os.path.join(ROOT, "version.json"), encoding="utf-8-sig"))["version"]
    src = open(os.path.join(ROOT, "eeg_studio", "__init__.py"), encoding="utf-8").read()
    assert f'default="{ver}"' in src, "the fallback version in eeg_studio/__init__.py must equal version.json (wheels have no version.json)"
    assert _pp()["tool"]["setuptools"]["dynamic"]["version"] == {"attr": "eeg_studio.__version__"}


def test_core_imports_without_qt():
    import subprocess, sys
    code = ("import sys; sys.path.insert(0, sys.argv[1]); sys.modules['PySide6'] = None; "
            "import eeg_studio.cli, eeg_studio.presets, eeg_studio.core.runner; print('ok')")
    r = subprocess.run([sys.executable, "-I", "-c", code, ROOT], capture_output=True, text=True)
    assert r.returncode == 0 and "ok" in r.stdout, r.stderr


def test_gui_command_explains_missing_qt(monkeypatch, capsys):
    import sys
    from eeg_studio import __main__ as M
    monkeypatch.setitem(sys.modules, "PySide6", None)
    assert M.main() == 2
    assert "eeg-studio[gui]" in capsys.readouterr().err
