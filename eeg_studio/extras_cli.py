"""Command line for the Update 5 analyses that need events or a whole recording.

  python -m eeg_studio.extras_cli microstates --edf file.edf --out out.csv [--k 4] [--channels Fp1,...]
  python -m eeg_studio.extras_cli erp --edf file.edf --events events.csv --out erp.csv [--tmin -0.2 --tmax 0.8 --window 0.25,0.5 --polarity +]
  python -m eeg_studio.extras_cli ersp --edf file.edf --events events.csv --out ersp.csv [--fmin 4 --fmax 40 --tmin -1 --tmax 1.5 --baseline -0.5,-0.1]
  python -m eeg_studio.extras_cli hrv --edf file.edf --ecg-channel ECG --out hrv.csv
  python -m eeg_studio.extras_cli nbs --group-a DIR_A --group-b DIR_B --out nbs.csv [--matrix PLI --threshold 3.0 --perms 1000]
events.csv: one column named 'time' (seconds) [optional 'condition'].  --edf takes any format EEG Studio reads (EDF, BDF, BrainVision, EEGLAB, ...), loaded with MNE.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def _header_factor(raw, name, edf_like):
    """Factor that turns MNE's value back into the number written in the file.

    EDF, BDF and GDF: MNE scales only channels whose header unit it reads as microvolt or millivolt.
    Other formats: MNE holds volts, which are given here in microvolts.
    """
    if edf_like:
        return {"\u00b5V": 1e6, "mV": 1e3}.get(raw._orig_units.get(name), 1.0)
    unit = raw.info["chs"][raw.ch_names.index(name)]["unit"]
    return 1e6 if unit == 107 else 1.0                         # 107 = FIFF_UNIT_V


def _open(path, **kwargs):
    """Open one recording with the EEG Studio loader. Every channel is read as a measured signal."""
    from .core.dataset import read_raw_file
    edf_like = Path(path).suffix.lower() in (".edf", ".bdf", ".gdf")
    if edf_like:
        kwargs["stim_channel"] = False
    try:
        return read_raw_file(str(path), **kwargs), edf_like
    except (ValueError, RuntimeError) as e:
        raise SystemExit(str(e))


def _values(raw, edf_like, names):
    data = raw.get_data(picks=[raw.ch_names.index(n) for n in names])
    return data * np.array([[_header_factor(raw, n, edf_like)] for n in names])


def load(edf, channels=None):
    """(X (channels, samples), sampling rate, channel names) in the unit of the file (usually microvolt)."""
    raw, edf_like = _open(edf)
    names = list(raw.ch_names)
    if channels:
        want = [c.strip().upper() for c in channels.split(",")]
        names = [n for n in names if any(n.upper().replace("EEG", "").strip(" -_").startswith(w) for w in want)]
        if not names:
            raise SystemExit(f"none of the requested channels is in this file (channels: {', '.join(raw.ch_names)})")
    return _values(raw, edf_like, names), float(raw.info["sfreq"]), names


def main(argv=None):
    from .core import extras as E, time_frequency as TF
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("microstates"); a.add_argument("--edf", required=True); a.add_argument("--out", required=True)
    a.add_argument("--k", type=int, default=4); a.add_argument("--channels"); a.add_argument("--seed", type=int, default=0)
    b = sub.add_parser("erp"); b.add_argument("--edf", required=True); b.add_argument("--events", required=True); b.add_argument("--out", required=True)
    b.add_argument("--tmin", type=float, default=-0.2); b.add_argument("--tmax", type=float, default=0.8)
    b.add_argument("--window", default="0.25,0.5"); b.add_argument("--polarity", default="+"); b.add_argument("--channels"); b.add_argument("--reject-ptp", type=float)
    c = sub.add_parser("ersp"); c.add_argument("--edf", required=True); c.add_argument("--events", required=True); c.add_argument("--out", required=True)
    c.add_argument("--fmin", type=float, default=4.0); c.add_argument("--fmax", type=float, default=40.0)
    c.add_argument("--tmin", type=float, default=-1.0); c.add_argument("--tmax", type=float, default=1.5)
    c.add_argument("--baseline", default="-0.5,-0.1"); c.add_argument("--channels")
    h = sub.add_parser("hrv"); h.add_argument("--edf", required=True); h.add_argument("--ecg-channel", default="ECG"); h.add_argument("--out", required=True)
    g = sub.add_parser("nbs"); g.add_argument("--group-a", required=True); g.add_argument("--group-b", required=True); g.add_argument("--out", required=True)
    g.add_argument("--matrix", default="PLI"); g.add_argument("--threshold", type=float, default=3.0); g.add_argument("--perms", type=int, default=1000)
    n = ap.parse_args(argv)
    if n.cmd == "nbs":
        return _nbs(n)
    if n.cmd == "hrv":
        return _hrv(n)
    X, fs, labs = load(n.edf, getattr(n, "channels", None))
    if n.cmd == "microstates":
        r = E.microstates(X, fs, n.k, seed=n.seed)
        st = r["stats"]; st.to_csv(n.out, index=False)
        pd.DataFrame(r["maps"], columns=labs).to_csv(Path(n.out).with_name(Path(n.out).stem + "_maps.csv"), index_label="class")
        print(st.to_string(index=False)); print("total GEV", round(r["gev_total"], 3))
    elif n.cmd == "ersp":
        ev = pd.read_csv(n.events)
        ep, t, keep = E.cut_epochs(X, fs, ev["time"].values, n.tmin, n.tmax)
        if len(ep) == 0:
            raise SystemExit("no event has enough data around it")
        b = tuple(float(x) for x in n.baseline.split(","))
        r = TF.ersp_itpc(ep, fs, t, np.arange(n.fmin, n.fmax + 1e-9, 2.0), b)
        rows = []
        for ci, lab in enumerate(labs):
            for fi, f in enumerate(r["freqs"]):
                for band, (lo, hi) in {"early": (0.0, 0.3), "late": (0.3, 0.8)}.items():
                    m = (t >= lo) & (t < hi)
                    rows.append({"channel": lab, "freq": f, "window": band, "n_trials": len(ep),
                                 "ERSP_dB": float(r["ersp"][ci, fi, m].mean()), "ITPC": float(r["itpc"][ci, fi, m].mean())})
        pd.DataFrame(rows).to_csv(n.out, index=False); print(f"{len(rows)} rows -> {n.out}")
    else:
        ev = pd.read_csv(n.events)
        ep, t, keep = E.cut_epochs(X, fs, ev["time"].values, n.tmin, n.tmax)
        erp, used = E.erp_average(ep, t, (n.tmin, 0.0), n.reject_ptp)
        w = tuple(float(x) for x in n.window.split(","))
        rows = [{"channel": labs[c], "n_epochs": used, **E.peak_measures(erp[c], t, w, n.polarity)} for c in range(len(labs))]
        pd.DataFrame(rows).to_csv(n.out, index=False); print(pd.DataFrame(rows).to_string(index=False))


def _hrv(n):
    from .core import hrv as HRV
    header, edf_like = _open(n.edf, preload=False)
    match = [c for c in header.ch_names if n.ecg_channel.upper() in c.upper()]
    if not match:
        raise SystemExit(f"no channel containing '{n.ecg_channel}' in this file (channels: {', '.join(header.ch_names)})")
    # EDF, BDF and GDF: read this channel alone, so that it keeps its own sampling rate
    raw, edf_like = _open(n.edf, include=match[:1]) if edf_like else _open(n.edf)
    r = HRV.hrv_from_ecg(_values(raw, edf_like, match[:1])[0], float(raw.info["sfreq"]))
    pd.DataFrame([{"channel": match[0], **r}]).to_csv(n.out, index=False)
    print(r)


def _nbs(n):
    import glob
    import os
    from .core import nbs as NBS

    def load_group(d):
        mats = []
        for f in sorted(glob.glob(os.path.join(d, "**", "matrices.npz"), recursive=True)):
            z = np.load(f, allow_pickle=True)
            if n.matrix in z.files:
                mats.append(z[n.matrix])
        return mats
    a, b = load_group(n.group_a), load_group(n.group_b)
    if len(a) < 3 or len(b) < 3:
        raise SystemExit(f"need at least 3 subjects per group with a '{n.matrix}' matrix in matrices.npz "
                         f"(found {len(a)} and {len(b)}); run the pipeline with 'Save connectivity matrices' on.")
    r = NBS.nbs(np.array(a), np.array(b), n.threshold, n.perms)
    rows = [{"component": i + 1, "n_edges": c["n_edges"], "n_nodes": len(c["nodes"]), "p_fwe": c["p"],
             "nodes": " ".join(map(str, c["nodes"]))} for i, c in enumerate(r["components"])]
    pd.DataFrame(rows).to_csv(n.out, index=False)
    print(pd.DataFrame(rows).to_string(index=False) if rows else "no supra-threshold component")


if __name__ == "__main__":
    main()
