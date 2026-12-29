"""Settings notes (1.15.3): combinations that run without an error but may not give what the user expects.

Qt-free. The same texts are logged at the start of a run, listed by ``eeg-studio-cli --check`` and written into
run_report.json. They never change a setting or a value."""
from __future__ import annotations

from typing import List

from .measure_specs import SINGLE_CHANNEL_BY_KEY
from .min_length import too_short

GAMMA_TOP = 45.0        # upper edge of the Gamma band used by the band-power measures
SHORT_SECONDS = 60.0    # less analysed signal than this per recording is reported


def config_notes(cfg) -> List[str]:
    notes: List[str] = []
    filtering = cfg.preprocessing_mode.get("bandpass") != "skip"
    if filtering and cfg.enabled_connectivity and cfg.conn_fmin < cfg.highpass_hz:
        notes.append(f"Connectivity band starts at {cfg.conn_fmin:g} Hz, below the high-pass filter ({cfg.highpass_hz:g} Hz): "
                     "the part below the filter carries little signal.")
    if filtering and "frequency_domain_features" in cfg.enabled_single and cfg.lowpass_hz < GAMMA_TOP:
        notes.append(f"The low-pass filter ({cfg.lowpass_hz:g} Hz) cuts into the Gamma band (30-{GAMMA_TOP:g} Hz): "
                     "do not interpret Gamma power without this limitation.")
    seconds = cfg.max_epochs * cfg.epoch_duration
    if cfg.max_epochs and seconds < SHORT_SECONDS:
        notes.append(f"Only {cfg.max_epochs} epochs x {cfg.epoch_duration:g} s = {seconds:g} s of each recording are analysed. "
                     "Set the maximum number of epochs to 0 to use the whole recording.")
    for key, need in too_short(cfg.enabled_single, cfg.epoch_duration, cfg.target_sfreq):
        spec = SINGLE_CHANNEL_BY_KEY.get(key)
        notes.append(f"{spec.label if spec else key} needs at least {need} samples per epoch, but {cfg.epoch_duration:g} s at "
                     f"{cfg.target_sfreq:g} Hz gives {int(round(cfg.epoch_duration * cfg.target_sfreq))}: its columns will be empty. "
                     f"Use epochs of {need / cfg.target_sfreq:.2f} s or longer.")
    return notes


def ignored_files(units) -> List[dict]:
    """Recordings left out because another file has the same subject and label."""
    out = []
    for u in units:
        for path in u.get("ignored") or []:
            used = u.get("file")
            used = used.get("file_path") if isinstance(used, dict) else used
            out.append({"unit": u.get("uid"), "ignored": path, "used": used})
    return out
