"""The event / whole-recording commands run from a plain clone (no Data Quality Checker files)."""
import sys

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("mne")

from eeg_studio import extras_cli  # noqa: E402

FS, SEC = 256, 70


def write_edf(path, signals, sec=SEC):
    """Minimal EDF writer. signals: (label, unit, fs, samples, physical maximum)."""
    ns = len(signals)

    def f(v, n):
        return str(v).ljust(n)[:n].encode("latin-1")

    head = (f("0", 8) + f("X", 80) + f("X", 80) + f("01.01.26", 8) + f("00.00.00", 8) + f(256 * (ns + 1), 8)
            + f("", 44) + f(sec, 8) + f(1, 8) + f(ns, 4))
    columns = [([s[0] for s in signals], 16), ([""] * ns, 80), ([s[1] for s in signals], 8),
               ([-s[4] for s in signals], 8), ([s[4] for s in signals], 8), ([-32768] * ns, 8), ([32767] * ns, 8),
               ([""] * ns, 80), ([s[2] for s in signals], 8), ([""] * ns, 32)]
    for values, width in columns:
        head += b"".join(f(v, width) for v in values)
    body = bytearray()
    for r in range(sec):
        for _, _, fs, x, pmax in signals:
            block = x[r * fs:(r + 1) * fs]
            body += np.round((block + pmax) / (2 * pmax) * 65535 - 32768).astype("<i2").tobytes()
    path.write_bytes(head + bytes(body))


def make_ecg(fs, sec=SEC, bpm=75):
    t = np.arange(sec * fs) / fs
    beats = np.arange(0.5, sec - 0.5, 60.0 / bpm)
    return sum(1000.0 * np.exp(-0.5 * ((t - b) / 0.012) ** 2) for b in beats)


@pytest.fixture(autouse=True)
def no_quality_checker(monkeypatch):
    """Importing a Data Quality Checker module fails, as it does in a plain clone."""
    for name in ("dq_insight", "dq_split", "dq_formats"):
        monkeypatch.setitem(sys.modules, name, None)


@pytest.fixture
def recording(tmp_path):
    rng = np.random.default_rng(0)
    signals = [(n, "uV", FS, rng.standard_normal(FS * SEC) * 20, 500) for n in ("Fp1", "Fp2", "C3", "C4", "O1", "O2")]
    signals.append(("ECG", "uV", 128, make_ecg(128), 2000))
    path = tmp_path / "rec.edf"
    write_edf(path, signals)
    events = tmp_path / "events.csv"
    pd.DataFrame({"time": np.arange(3.0, 60.0, 3.0)}).to_csv(events, index=False)
    return path, events, signals


def test_load_returns_values_in_the_header_unit(tmp_path):
    x = np.random.default_rng(1).standard_normal(FS * 10) * 20
    path = tmp_path / "units.edf"
    write_edf(path, [("a", "uV", FS, x, 500), ("b", "mV", FS, x / 1000, 1), ("c", "", FS, x, 500),
                     ("Status", "", FS, x, 500)], sec=10)
    X, fs, labels = extras_cli.load(str(path))
    assert labels == ["a", "b", "c", "Status"] and fs == FS
    np.testing.assert_allclose(X[0], x, atol=0.02)
    np.testing.assert_allclose(X[1], x / 1000, atol=4e-5)
    np.testing.assert_allclose(X[2], x, atol=0.02)
    np.testing.assert_allclose(X[3], x, atol=0.02)


def test_channel_selection(recording):
    _, _, labels = extras_cli.load(str(recording[0]), "fp1, c3")
    assert labels == ["Fp1", "C3"]


def test_unknown_channel_selection_is_explained(recording):
    with pytest.raises(SystemExit, match="channels"):
        extras_cli.load(str(recording[0]), "Zz")


def test_microstates_command(recording, tmp_path):
    out = tmp_path / "ms.csv"
    extras_cli.main(["microstates", "--edf", str(recording[0]), "--out", str(out),
                     "--channels", "Fp1,Fp2,C3,C4,O1,O2"])
    assert len(pd.read_csv(out)) == 4
    assert list(pd.read_csv(tmp_path / "ms_maps.csv").columns[1:]) == ["Fp1", "Fp2", "C3", "C4", "O1", "O2"]


def test_erp_command(recording, tmp_path):
    out = tmp_path / "erp.csv"
    extras_cli.main(["erp", "--edf", str(recording[0]), "--events", str(recording[1]), "--out", str(out),
                     "--channels", "C3,C4"])
    table = pd.read_csv(out)
    assert list(table["channel"]) == ["C3", "C4"] and (table["n_epochs"] == 19).all()


def test_ersp_command(recording, tmp_path):
    out = tmp_path / "ersp.csv"
    extras_cli.main(["ersp", "--edf", str(recording[0]), "--events", str(recording[1]), "--out", str(out),
                     "--channels", "C3", "--fmax", "12"])
    table = pd.read_csv(out)
    assert set(table["window"]) == {"early", "late"} and np.isfinite(table["ERSP_dB"]).all()


def test_hrv_command(recording, tmp_path):
    out = tmp_path / "hrv.csv"
    extras_cli.main(["hrv", "--edf", str(recording[0]), "--out", str(out)])
    row = pd.read_csv(out).iloc[0]
    assert row["channel"] == "ECG" and abs(row["HR_Mean"] - 75) < 1


def test_hrv_missing_channel_is_explained(recording, tmp_path):
    with pytest.raises(SystemExit, match="no channel containing"):
        extras_cli.main(["hrv", "--edf", str(recording[0]), "--ecg-channel", "EKG", "--out", str(tmp_path / "h.csv")])


def test_formats_held_in_volts_are_returned_in_microvolts(tmp_path):
    import mne
    x = np.random.default_rng(2).standard_normal(FS * 10) * 20
    info = mne.create_info(["C3", "C4"], FS, "eeg")
    path = tmp_path / "rec_raw.fif"
    mne.io.RawArray(np.vstack([x, x]) * 1e-6, info, verbose="ERROR").save(path, verbose="ERROR")
    X, _, _ = extras_cli.load(str(path))
    np.testing.assert_allclose(X[0], x, atol=1e-4)
