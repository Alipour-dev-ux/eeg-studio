"""Make *-epo.fif files from real recordings with EEG Studio's own loading, preprocessing and epoching,
so the reference tools see exactly the epochs EEG Studio sees. RUN ON YOUR OWN COMPUTER (needs mne).

    py -m validation.make_epochs --data "D:\\LEMON\\preprocessed" --out "D:\\lemon_epochs" --n-subjects 20 --condition EC
    py -m validation.compare_external --epochs-dir "D:\\lemon_epochs" --out validation_results_lemon

Choices (all written to manifest.json):
  * subjects: the first N in sorted order (no hand picking, so the selection cannot be biased);
  * preprocessing: EEG Studio defaults (PipelineConfig), the same code path as a normal run;
  * channels: the first --max-channels channels (in the first subject's order) that every selected recording has;
  * epochs: the first --max-epochs epochs of each recording.
This script was written without access to real recordings or to MNE; the pure selection logic is unit-tested.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np


def common_channels(ch_lists, max_channels):
    """Ordered (first list's order) intersection of all channel-name lists, cut to max_channels (0 = all)."""
    if not ch_lists:
        return []
    keep = set(ch_lists[0])
    for c in ch_lists[1:]:
        keep &= set(c)
    out = [c for c in ch_lists[0] if c in keep]
    return out[:max_channels] if max_channels and max_channels > 0 else out


def select_epoch_arrays(units, max_channels=10, max_epochs=30):
    """units: {uid: (ch_names, data[n_ep, n_ch, n_t], sfreq)}. Returns (channels, {uid: data_sel}, sfreq).

    Every unit must share one sampling rate; channels are the common set; the first max_epochs epochs are kept."""
    uids = sorted(units)
    sfreqs = {round(float(units[u][2]), 6) for u in uids}
    if len(sfreqs) != 1:
        raise ValueError(f"recordings have different sampling rates after preprocessing: {sorted(sfreqs)}")
    chans = common_channels([list(units[u][0]) for u in uids], max_channels)
    if not chans:
        raise ValueError("no channel is present in every selected recording")
    out = {}
    for u in uids:
        names, data, _ = units[u]
        idx = [list(names).index(c) for c in chans]
        d = np.asarray(data)[:, idx, :]
        out[u] = d[:max_epochs] if max_epochs and max_epochs > 0 else d
    return chans, out, sfreqs.pop()


def single_unit_structure(unit):
    """The structure dict EEG Studio's load_subject expects for one analysis unit (unit['file'] is the recording record)."""
    return {"file_map": {unit["uid"]: [unit["file"]]}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="dataset folder (any depth; .set/.fdt, .vhdr, .edf, .bdf, .fif)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n-subjects", type=int, default=20)
    ap.add_argument("--condition", default="", help="label to keep, e.g. EC; empty = every label found")
    ap.add_argument("--max-channels", type=int, default=10)
    ap.add_argument("--max-epochs", type=int, default=30)
    a = ap.parse_args()

    import mne
    from eeg_studio.core import dataset as D
    from eeg_studio.core.config import PipelineConfig

    cfg = PipelineConfig()                      # EEG Studio defaults
    structure = D.detect_folder_structure(a.data)
    subjects = sorted(structure["subjects"])[: a.n_subjects]
    units, problems = D.select_units(structure["file_map"], subjects, [a.condition] if a.condition else None)
    for p in problems:
        print("skipped:", p)
    if not units:
        raise SystemExit("no usable recordings")

    loaded, files = {}, {}
    for u in units:
        raw, info = D.load_subject(u["uid"], single_unit_structure(u), cfg)
        if raw is None:
            print("skipped:", u["uid"], info.get("error"))
            continue
        epochs, data = D.create_epochs_from_raw(raw, cfg)
        if epochs is None:
            print("skipped (no epochs):", u["uid"])
            continue
        loaded[u["uid"]] = (list(raw.ch_names), data, float(raw.info["sfreq"]), epochs)
        files[u["uid"]] = u["file"]["file_path"]
        print("ok:", u["uid"], data.shape)

    if not loaded:
        raise SystemExit("no recording could be loaded; see the 'skipped' lines above")
    chans, sel, sfreq = select_epoch_arrays({k: v[:3] for k, v in loaded.items()}, a.max_channels, a.max_epochs)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for uid, data in sel.items():
        info = mne.create_info(chans, sfreq, "eeg")
        mne.EpochsArray(data, info, verbose="ERROR").save(out / f"{uid}-epo.fif", overwrite=True, verbose="ERROR")
    manifest = {"n_units": len(sel), "units": {u: files[u] for u in sel}, "channels": chans, "sfreq": sfreq,
                "max_epochs": a.max_epochs, "condition": a.condition or "(all)",
                "preprocessing": "EEG Studio PipelineConfig defaults", "mne_version": mne.__version__,
                "config": cfg.to_dict() if hasattr(cfg, "to_dict") else str(cfg)}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str), encoding="utf-8")
    print(f"wrote {len(sel)} files to {out} (channels: {len(chans)}, sfreq {sfreq})")


if __name__ == "__main__":
    main()
