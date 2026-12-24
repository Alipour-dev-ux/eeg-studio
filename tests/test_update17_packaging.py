"""1.15.0: pyproject.toml matches the code (entry points resolve, version is the suite version, deps cover the imports)."""
import importlib
import pathlib
import re
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
PP = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_entry_points_resolve():
    scripts = PP["project"]["scripts"]
    assert scripts["eeg-studio-cli"] == "eeg_studio.cli:main"
    mod, func = scripts["eeg-studio-cli"].split(":")
    assert callable(getattr(importlib.import_module(mod), func))
    gui = PP["project"]["gui-scripts"]["eeg-studio"]
    src = (ROOT / "eeg_studio" / "gui" / "app.py").read_text(encoding="utf-8")
    assert gui == "eeg_studio.gui.app:run" and re.search(r"^def run\(", src, re.M)   # PySide6 is not imported here


def test_version_matches_package():
    import eeg_studio
    assert PP["project"]["version"] == eeg_studio.__version__


def test_dependencies_cover_third_party_imports():
    deps = {re.split(r"[<>=\[ ]", d)[0].lower().replace("_", "-") for d in PP["project"]["dependencies"]}
    for need in ("numpy", "scipy", "pandas", "scikit-learn", "networkx", "mne", "mne-connectivity", "statsmodels", "matplotlib"):
        assert need in deps, need
    assert "pyside6-essentials" in {d.split("[")[0].lower() for d in PP["project"]["optional-dependencies"]["gui"]}
    assert PP["project"]["name"] == "eeg-studio" and "IA" + "UM" not in (ROOT / "pyproject.toml").read_text()
