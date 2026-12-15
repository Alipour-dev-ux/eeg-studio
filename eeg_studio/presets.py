"""Dataset presets (1.14.0): ready-made setting overrides for public resting-state sets. Qt-free.

The numbers come from the dataset papers (LEMON: Babayan et al. 2019, Sci Data; CHBMP: Valdes-Sosa et al. 2021, Sci Data).
A preset only changes preprocessing settings; the dataset folder, the output folder and the measure choice are kept.
Every preset carries notes that tell the user what to check, because a preset is a starting point, not a guarantee."""
from __future__ import annotations

from typing import Dict

PRESETS: Dict[str, dict] = {
    "LEMON, preprocessed (EEGLAB .set)": {
        "settings": {"target_sfreq": 250.0, "highpass_hz": 1.0, "lowpass_hz": 40.0,
                     "preprocessing_mode": {"pick_eeg": "always", "interpolate_bads": "auto", "resample": "auto",
                                            "notch": "skip", "bandpass": "skip", "rereference": "auto"},
                     "ica": False, "asr": False},
        "notes": ["The LEMON preprocessed files are already 250 Hz, band-passed 1-45 Hz, cleaned of extreme segments and "
                  "ICA-cleaned (eye and heartbeat components removed). Filtering again, ICA and ASR are therefore switched off.",
                  "Eyes-closed and eyes-open are separate files: use the Conditions list on the Dataset page (EC, EO).",
                  "The low-pass of 40 Hz is a project choice; the files themselves go up to 45 Hz."],
    },
    "LEMON, raw (BrainVision)": {
        "settings": {"target_sfreq": 250.0, "highpass_hz": 1.0, "lowpass_hz": 40.0,
                     "preprocessing_mode": {"pick_eeg": "always", "interpolate_bads": "auto", "resample": "always",
                                            "notch": "auto", "bandpass": "always", "rereference": "auto"},
                     "ica": True, "asr": False},
        "notes": ["Raw LEMON is 2500 Hz, 62 channels (61 EEG + 1 VEOG), reference FCz. It is resampled to 250 Hz.",
                  "Recordings alternate 60 s eyes-closed and eyes-open blocks (markers S210 = closed, S200 = open); "
                  "the pipeline does not split them by marker, so check how your files are separated.",
                  "ICA (eye components) is on because the raw files are not cleaned. The mains frequency of the site "
                  "is not stated in the dataset description I used: check the line-noise report and set the notch (50 or 60) by hand if needed."],
    },
    "CHBMP (Cuban Human Brain Mapping Project)": {
        "settings": {"target_sfreq": 200.0, "highpass_hz": 1.0, "lowpass_hz": 40.0,
                     "preprocessing_mode": {"pick_eeg": "always", "interpolate_bads": "auto", "resample": "auto",
                                            "notch": "skip", "bandpass": "always", "rereference": "auto"},
                     "ica": False, "asr": False, "channel_mode": "common"},
        "notes": ["CHBMP is recorded at 200 Hz, band-passed 0.5-50 Hz, with a 60 Hz notch already applied and a linked-earlobe reference.",
                  "Because the data stop at 50 Hz, the low-pass is kept at 40 Hz and measures that need gamma above about 40 Hz are not reliable. "
                  "Muscle checks in the 25-100 Hz range of the Data Quality Checker are skipped for such files.",
                  "Montages have 64 or 120 scalp channels plus EOG/ECG: keep 'common healthy channels' so subjects stay comparable.",
                  "The brain-state labels (eyes closed baseline, eyes open/closed reactivity, hyperventilation) come from the file or marker names: select them in Conditions."],
    },
}


def names() -> list:
    return list(PRESETS)


def apply(cfg, name: str):
    """Apply a preset to a PipelineConfig in place (dataset and output folders and measures are kept). Returns the notes."""
    p = PRESETS[name]
    for k, v in p["settings"].items():
        setattr(cfg, k, dict(v) if isinstance(v, dict) else v)
    return list(p["notes"])
