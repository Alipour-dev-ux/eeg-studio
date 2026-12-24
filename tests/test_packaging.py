"""Repository-level packaging checks that complement test_update17_packaging.py (no network)."""
import os
import subprocess
import sys
import tomllib

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _pp():
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as fh:
        return tomllib.load(fh)


def _reqs(name):
    return {l.strip().lower() for l in open(os.path.join(ROOT, name), encoding="utf-8")
            if l.strip() and not l.startswith(("#", "-r"))}


def test_optional_extra_matches_requirements_optional():
    assert {d.lower() for d in _pp()["project"]["optional-dependencies"]["optional"]} == _reqs("requirements-optional.txt")


def test_version_json_matches_pyproject():
    import json
    ver = json.load(open(os.path.join(ROOT, "version.json"), encoding="utf-8-sig"))["version"]
    assert _pp()["project"]["version"] == ver


def test_core_imports_without_qt():
    code = ("import sys; sys.path.insert(0, sys.argv[1]); sys.modules['PySide6'] = None; "
            "import eeg_studio.cli, eeg_studio.presets, eeg_studio.core.runner; print('ok')")
    r = subprocess.run([sys.executable, "-I", "-c", code, ROOT], capture_output=True, text=True)
    assert r.returncode == 0 and "ok" in r.stdout, r.stderr


def test_gui_command_explains_missing_qt(monkeypatch, capsys):
    from eeg_studio.gui import app
    monkeypatch.setitem(sys.modules, "PySide6", None)
    assert app.run() == 2
    assert "eeg-studio[gui]" in capsys.readouterr().err
