"""
EEG Studio - dataset discovery, loading, smart preprocessing and epoching.

Logic is taken from EEG_pipline_finale_fixed.py (sections 2, 3 and 12). Global
settings became a PipelineConfig; print() became logging. MNE is imported lazily
so the GUI starts fast and the rest of the core stays importable without it.
"""
from __future__ import annotations

import logging
import os
import re
from typing import Dict, List, Optional, Tuple

import numpy as np

from .config import PipelineConfig

log = logging.getLogger("eeg_studio.dataset")

SUPPORTED_FORMATS = {
    '.set':  ('EEGLAB',        'read_raw_eeglab',      ['.fdt']),
    '.vhdr': ('BrainVision',   'read_raw_brainvision', ['.eeg', '.vmrk']),
    '.edf':  ('EDF',           'read_raw_edf',         []),
    '.bdf':  ('Biosemi BDF',   'read_raw_bdf',         []),
    '.fif':  ('FIF',           'read_raw_fif',         []),
    '.gdf':  ('GDF',           'read_raw_gdf',         []),
    '.cnt':  ('Neuroscan CNT', 'read_raw_cnt',         []),
    '.mff':  ('EGI MFF',       'read_raw_egi',         []),        # a folder named *.mff, listed as one recording
    '.egi':  ('EGI simple binary', 'read_raw_egi',     []),
    '.cdt':  ('Curry',         'read_raw_curry',       []),
    '.nedf': ('NeuroElectrics', 'read_raw_nedf',       []),
    '.nxe':  ('eXimia',        'read_raw_eximia',      []),
    '.lay':  ('Persyst',       'read_raw_persyst',     []),
}
DIRECTORY_FORMATS = ('.mff',)                     # recordings that are folders


# ═══════════════════════════════════════════════════════════════════════
#  Dataset analyzer
# ═══════════════════════════════════════════════════════════════════════
def detect_file_format(file_path: str) -> dict:
    ext = os.path.splitext(file_path)[1].lower()
    if ext in SUPPORTED_FORMATS:
        fmt_name, reader, companions = SUPPORTED_FORMATS[ext]
        return {'format_name': fmt_name, 'reader_function': reader,
                'extension': ext, 'required_companions': companions,
                'is_supported': reader is not None}
    return {'format_name': 'Unknown', 'reader_function': None,
            'extension': ext, 'required_companions': [], 'is_supported': False}


_EXT_ORDER = {ext: i for i, ext in enumerate(SUPPORTED_FORMATS)}
# companion extension -> primary extensions it belongs to  (.fdt -> .set, .eeg/.vmrk -> .vhdr)
_COMPANION_OF: Dict[str, List[str]] = {}
for _ext, (_n, _r, _comp) in SUPPORTED_FORMATS.items():
    for _c in _comp:
        _COMPANION_OF.setdefault(_c, []).append(_ext)

_KNOWN_COND = {'ec': 'EC', 'eo': 'EO'}
_EYES_RE = re.compile(r'eyes[_\- ]?(closed|open)', re.IGNORECASE)
_SUB_RE = re.compile(r'(?:^|[^A-Za-z0-9])sub-([A-Za-z0-9]+)', re.IGNORECASE)
_KV_RE = re.compile(r'^(ses|task|run|acq|cond|condition|rec|dir|echo|part|split|desc|block|session)-[A-Za-z0-9]+$',
                    re.IGNORECASE)
_NOISE = {'eeg', 'raw', 'data', 'preprocessed', 'preproc', 'cleaned', 'clean', 'processed', 'set', 'epo'}
_PREPROC_RE = re.compile(r'preproc|cleaned|processed', re.IGNORECASE)


def _supported_ext(name: str) -> str | None:
    ext = os.path.splitext(name)[1].lower()
    return ext if ext in SUPPORTED_FORMATS else None


def _split_tokens(text: str) -> List[str]:
    text = _EYES_RE.sub(lambda m: 'EC' if m.group(1).lower() == 'closed' else 'EO', text)
    return [t.strip('-') for t in re.split(r'[_.\s]+', text) if t.strip('-')]


def parse_recording_name(file_path: str, root_path: str) -> dict:
    """Subject id and label tokens of one recording - no dataset-specific names are assumed.

    Subject: `sub-XXXX` in the file name (else in a parent folder). Without it, tokens that contain a digit
    (S01, patient7) form the subject, and purely alphabetic tokens are labels; a name without any digit token is
    taken as the subject unless it carries EC/EO.
    Label tokens: BIDS entities (ses-1, task-rest, run-02 ...), EC/EO (also "eyes closed/open", or a parent folder
    named EC/EO) and any other word next to the subject id (e.g. 'memory', 'pre', 'post'); generic words such as
    'eeg' or 'preprocessed' are ignored. `condition` is the tokens joined with '_' (may be '').
    """
    stem = os.path.splitext(os.path.basename(file_path))[0]
    rel_dirs = [d for d in os.path.relpath(os.path.dirname(file_path), root_path).replace('\\', '/').split('/')
                if d and d != '.']
    labels: List[str] = []
    sid = None
    m = _SUB_RE.search(stem)
    if m:
        sid = m.group(1)
        residual = stem[:m.start()] + ' ' + stem[m.end():]
        toks = _split_tokens(residual)
        for t in toks:
            if t.lower() in _NOISE:
                continue
            labels.append(_KNOWN_COND.get(t.lower(), t.lower() if _KV_RE.match(t) else t))
    else:
        for d in reversed(rel_dirs):
            md = _SUB_RE.search(d)
            if md:
                sid = md.group(1)
                break
        toks = [t for t in _split_tokens(stem) if t.lower() not in _NOISE]
        id_toks = []
        has_digit_tok = any(any(ch.isdigit() for ch in t) and not _KV_RE.match(t) for t in toks)
        for t in toks:
            if _KV_RE.match(t):
                labels.append(t.lower())
            elif t.lower() in _KNOWN_COND:
                labels.append(_KNOWN_COND[t.lower()])
            elif any(ch.isdigit() for ch in t) or not (has_digit_tok or sid):
                id_toks.append(t)
            else:
                labels.append(t)
        if sid is None:
            sid = '_'.join(id_toks) or stem
    if not any(t in ('EC', 'EO') for t in labels):
        for d in reversed(rel_dirs):
            kc = [_KNOWN_COND[t.lower()] for t in _split_tokens(d) if t.lower() in _KNOWN_COND]
            if kc:
                labels.append(kc[0])
                break
    seen, uniq = set(), []
    for t in labels:
        if t not in seen:
            seen.add(t)
            uniq.append(t)
    kind = 'preprocessed' if _PREPROC_RE.search(os.path.abspath(file_path)) else ''
    return {'subject': sid, 'tokens': uniq, 'condition': '_'.join(uniq), 'kind': kind}


def unit_id(subject: str, condition: str) -> str:
    """Key used for progress rows, result parts and the 'unit' field: <subject>_<label> (or the subject)."""
    return f"{subject}_{condition}" if condition else subject


def detect_folder_structure(root_path: str) -> dict:
    """Find every recording below `root_path` (any depth) and group them by subject.

    * The subject comes from `sub-XXXX` in the file or folder name (or the digit-bearing part of a plain name);
      `sub-01_EC.set` and `sub-01_EO.set` are ONE subject with two labels (conditions). Labels are whatever varies
      in the names (EC/EO, task-*, ses-*, 'pre'/'post' ...), not a fixed list.
    * An EEGLAB `.set` and its `.fdt` (BrainVision `.vhdr` with `.eeg`/`.vmrk`) form one recording; the companion
      files are never listed as recordings, and a missing companion is reported.
    * Result keys: file_map {subject: [recording dicts]}, subjects, conditions (all labels found),
      condition_counts, formats, missing_companions [(file, [missing ext])], orphans [companion files without a
      primary file].
    """
    root_path = os.path.abspath(root_path)
    if not os.path.exists(root_path):
        raise FileNotFoundError(f"Path does not exist: {root_path}")
    result = {'structure_type': 'unknown', 'subjects': [], 'file_map': {}, 'total_files': 0,
              'total_subjects': 0, 'root_path': root_path, 'conditions': [], 'condition_counts': {},
              'missing_companions': [], 'orphans': [], 'preprocessed_files': 0}
    in_sub_dir = in_root = False
    for dirpath, dirnames, filenames in os.walk(root_path):
        recording_dirs = [d for d in dirnames if os.path.splitext(d)[1].lower() in DIRECTORY_FORMATS]
        dirnames[:] = sorted(d for d in dirnames if not d.startswith('.') and d not in recording_dirs)
        filenames = list(filenames) + recording_dirs            # an .mff folder counts as one recording file
        names = {f.lower() for f in filenames}
        primaries = {os.path.splitext(f)[0].lower() for f in filenames if _supported_ext(f)}
        for fn in sorted(filenames):
            if fn.startswith('.'):
                continue
            path = os.path.join(dirpath, fn)
            ext = _supported_ext(fn)
            if ext is None:
                cext = os.path.splitext(fn)[1].lower()
                if cext in _COMPANION_OF and os.path.splitext(fn)[0].lower() not in primaries:
                    result['orphans'].append(path)
                continue
            stem = os.path.splitext(fn)[0]
            missing = [c for c in SUPPORTED_FORMATS[ext][2] if (stem + c).lower() not in names]
            info = parse_recording_name(path, root_path)
            rec = {'file_path': path, 'format': SUPPORTED_FORMATS[ext][0], 'extension': ext,
                   'subject': info['subject'], 'condition': info['condition'], 'tokens': info['tokens'],
                   'kind': info['kind'], 'missing_companions': missing}
            result['file_map'].setdefault(info['subject'], []).append(rec)
            if missing:
                result['missing_companions'].append((path, missing))
            if info['kind']:
                result['preprocessed_files'] += 1
            if os.path.normcase(dirpath) == os.path.normcase(root_path):
                in_root = True
            rel_parts = os.path.relpath(dirpath, root_path).replace('\\', '/').split('/')
            if any(part.lower().startswith('sub-') for part in rel_parts):
                in_sub_dir = True

    all_recs = [r for fs in result['file_map'].values() for r in fs]
    if len(all_recs) > 1:                       # a token present in EVERY recording says nothing (except EC/EO)
        common = set.intersection(*(set(r['tokens']) for r in all_recs)) - {'EC', 'EO'}
        if common:
            for r in all_recs:
                r['tokens'] = [t for t in r['tokens'] if t not in common]
                r['condition'] = '_'.join(r['tokens'])
    if result['file_map']:
        result['structure_type'] = 'bids' if in_sub_dir else ('flat' if in_root else 'nested')
    for files in result['file_map'].values():
        files.sort(key=lambda r: (r['condition'], 0 if r['kind'] else 1, _EXT_ORDER[r['extension']], r['file_path']))
    counts: Dict[str, int] = {}
    for files in result['file_map'].values():
        for r in files:
            counts[r['condition'] or '(none)'] = counts.get(r['condition'] or '(none)', 0) + 1
    result['condition_counts'] = dict(sorted(counts.items()))
    result['conditions'] = sorted(c for c in counts if c != '(none)')
    fmts: Dict[str, int] = {}
    for files in result['file_map'].values():
        for r in files:
            fmts[r['format']] = fmts.get(r['format'], 0) + 1
    result['formats'] = dict(sorted(fmts.items()))
    result['subjects'] = sorted(result['file_map'])
    result['total_subjects'] = len(result['subjects'])
    result['total_files'] = sum(len(v) for v in result['file_map'].values())
    return result


def _best(cands: List[dict]) -> dict:
    return sorted(cands, key=lambda r: (0 if r.get('kind') else 1, _EXT_ORDER[r['extension']], r['file_path']))[0]


def _unit(sid: str, cond: str, cands: List[dict], warning: Optional[str] = None) -> dict:
    best = _best(cands)
    ignored = sorted({r['file_path'] for r in cands if r['file_path'] != best['file_path']})
    if ignored:
        warning = (f"{len(ignored) + 1} recordings for {cond or 'this subject'}; using {os.path.basename(best['file_path'])}, "
                   f"not analysed: {', '.join(os.path.basename(f) for f in ignored)}")
    return {'uid': unit_id(sid, cond), 'subject': sid, 'condition': cond, 'file': best, 'warning': warning,
            'ignored': ignored}


def select_units(file_map: dict, subjects: List[str], conditions: Optional[List[str]] = None
                 ) -> Tuple[List[dict], List[dict]]:
    """Turn (subjects x label filter) into analysis units: one recording per subject and label.

    conditions: labels to keep (case-insensitive; a label may also match part of a file name); empty = every label
    found for the subject, each analysed separately.
    Returns (units, problems). unit = {uid, subject, condition, file, warning}; problem = {subject, message}.
    When several files claim the same subject+label, preprocessed ones and the most common format win and a
    warning names the file that was used.
    """
    wanted = [c.strip() for c in (conditions or []) if c and c.strip()]
    units: List[dict] = []
    problems: List[dict] = []
    for sid in subjects:
        recs = file_map.get(sid, [])
        if not recs:
            problems.append({'subject': sid, 'message': 'no recordings found for this subject'})
            continue
        by_cond: Dict[str, List[dict]] = {}
        for r in recs:
            by_cond.setdefault(r.get('condition', ''), []).append(r)
        if not wanted:
            units += [_unit(sid, c, by_cond[c]) for c in sorted(by_cond)]
            continue
        chosen: Dict[str, List[dict]] = {}
        for w in wanted:
            exact = [c for c in by_cond if c.lower() == w.lower()]
            if exact:
                chosen[exact[0]] = by_cond[exact[0]]
                continue
            named = [r for r in recs if w.lower() in os.path.basename(r['file_path']).lower()]
            if named:
                chosen.setdefault(w, []).extend(named)
        if chosen:
            units += [_unit(sid, c, chosen[c]) for c in sorted(chosen)]
        elif len(recs) == 1 and not recs[0].get('condition'):
            units.append(_unit(sid, '', recs, f"label {', '.join(wanted)!r} not found in the only recording's name; "
                                              "using it"))
        else:
            have = ', '.join(sorted(c or '(none)' for c in by_cond))
            problems.append({'subject': sid, 'message': f"no recording with label {', '.join(wanted)} (found: {have})"})
    return units, problems


def units_from_files(structure: dict, selected: List[str]) -> Tuple[List[dict], List[dict]]:
    """Units from an explicit file selection (paths relative to the dataset folder, or absolute).

    Several selected files with the same subject+label collapse to the best one (with a warning).
    """
    root = structure['root_path']
    by_path = {os.path.normcase(os.path.normpath(r['file_path'])): r
               for fs in structure['file_map'].values() for r in fs}
    groups: Dict[Tuple[str, str], List[dict]] = {}
    problems: List[dict] = []
    for rel in selected:
        key = os.path.normcase(os.path.normpath(rel if os.path.isabs(rel) else os.path.join(root, rel)))
        rec = by_path.get(key)
        if rec is None:
            problems.append({'subject': rel, 'message': 'selected file not found in the dataset folder'})
            continue
        groups.setdefault((rec['subject'], rec['condition']), []).append(rec)
    units = [_unit(sid, cond, groups[(sid, cond)]) for sid, cond in sorted(groups)]
    return units, problems


def rows_to_untick(recs: List[dict], units: List[dict], kept_uids) -> List[int]:
    """Table rows to untick after a quality review.

    A unit (subject + label) may be backed by several ticked files; only one of them was audited. Dropping the
    unit must untick EVERY row of that subject+label, otherwise the unaudited twin would still be analysed and
    could silently shrink the common channel set.
    """
    kept = set(kept_uids)
    dropped = {(u['subject'], u['condition']) for u in units if u['uid'] not in kept}
    return [i for i, r in enumerate(recs) if (r['subject'], r['condition']) in dropped]


def units_with_ticked_rows(recs: List[dict], units: List[dict], ticked_rows) -> List[str]:
    """uids of the units that still have at least one ticked row (the units a review should list)."""
    live = {(recs[i]['subject'], recs[i]['condition']) for i in ticked_rows}
    return [u['uid'] for u in units if (u['subject'], u['condition']) in live]


def read_raw_file(file_path: str, preload: bool = True, **kwargs):
    """Read one recording with the matching MNE reader. Raises on any problem (with a hint for companions)."""
    import mne
    fmt = detect_file_format(file_path)
    if not fmt['is_supported']:
        raise ValueError(f"unsupported format {fmt['extension']}")
    missing = [c for c in fmt['required_companions']
               if not os.path.exists(os.path.splitext(file_path)[0] + c)]
    try:
        return getattr(mne.io, fmt['reader_function'])(file_path, preload=preload, verbose='ERROR', **kwargs)
    except Exception as e:  # noqa: BLE001
        hint = f" (companion file missing next to it: {', '.join(missing)})" if missing else ""
        raise RuntimeError(f"cannot read {os.path.basename(file_path)}: {e}{hint}") from e


def load_eeg_file(file_path: str, preload: bool = True, **kwargs):
    """Like read_raw_file but logs and returns None instead of raising."""
    try:
        return read_raw_file(file_path, preload=preload, **kwargs)
    except Exception as e:  # noqa: BLE001
        log.error("%s", e)
        return None


def analyze_channels(raw) -> dict:
    import mne
    info = raw.info
    ch_types: Dict[int, int] = {}
    for ch in info['chs']:
        ch_types[ch['kind']] = ch_types.get(ch['kind'], 0) + 1
    F = mne.io.constants.FIFF
    names = {F.FIFFV_EEG_CH: 'EEG', F.FIFFV_MEG_CH: 'MEG', F.FIFFV_EOG_CH: 'EOG',
             F.FIFFV_ECG_CH: 'ECG', F.FIFFV_EMG_CH: 'EMG', F.FIFFV_STIM_CH: 'STIM'}
    summary = {names.get(k, f'type_{k}'): v for k, v in ch_types.items()}
    return {
        'n_channels': len(info['ch_names']),
        'channel_names': list(info['ch_names']),
        'channel_types': summary,
        'n_eeg_channels': summary.get('EEG', 0),
        'sampling_rate': info['sfreq'],
        'duration_seconds': raw.n_times / info['sfreq'],
    }


def peek_recording(file_path: str) -> Optional[dict]:
    """Read only the header of one recording (no data) for the dataset summary."""
    raw = load_eeg_file(file_path, preload=False)
    if raw is None:
        return None
    return analyze_channels(raw)


# ═══════════════════════════════════════════════════════════════════════
#  Smart preprocessing
# ═══════════════════════════════════════════════════════════════════════
def _has_custom_reference(info) -> bool:
    try:
        cref = info.get('custom_ref_applied', None)
        if cref is None:
            return False
        from mne.io.constants import FIFF
        if isinstance(cref, dict):
            return cref.get('kind', 0) != FIFF.FIFFV_MNE_NO_CUSTOM_REF
        return cref != FIFF.FIFFV_MNE_NO_CUSTOM_REF
    except Exception:  # noqa: BLE001
        return False


def _detect_line_noise(raw, candidates=(50.0, 60.0)):
    from scipy.signal import welch as _welch
    try:
        data = raw.get_data(picks='eeg')
    except Exception:  # noqa: BLE001
        return None, 1.0
    if data.size == 0:
        return None, 1.0
    sfreq = raw.info['sfreq']
    nperseg = min(1024, data.shape[1])
    if nperseg < 8:
        return None, 1.0
    freqs, psd = _welch(data, fs=sfreq, nperseg=nperseg, axis=-1)
    psd_mean = np.mean(psd, axis=0)
    best_freq, best_ratio = None, 1.0
    for f in candidates:
        if f >= sfreq / 2:
            continue
        idx = int(np.argmin(np.abs(freqs - f)))
        neighbors = [i for i in range(max(0, idx - 5), min(len(freqs), idx + 6)) if i != idx]
        if not neighbors:
            continue
        neighbor_mean = np.mean(psd_mean[neighbors]) + 1e-20
        ratio = psd_mean[idx] / neighbor_mean
        if ratio > best_ratio:
            best_ratio, best_freq = ratio, f
    return best_freq, best_ratio


def inspect_preprocessing(raw, cfg: PipelineConfig) -> dict:
    info = raw.info
    report = {
        'original_sfreq':   float(info['sfreq']),
        'current_highpass': float(info.get('highpass', 0) or 0),
        'current_lowpass':  float(info.get('lowpass', info['sfreq'] / 2) or info['sfreq'] / 2),
        'n_bads':           len(info['bads']),
        'bads':             list(info['bads']),
        'has_custom_ref':   _has_custom_reference(info),
    }
    line_freq, line_ratio = _detect_line_noise(raw)
    report['line_freq'] = line_freq
    report['line_ratio'] = float(line_ratio)
    report['line_noise_present'] = bool(line_ratio > cfg.line_noise_threshold)
    report['needs_resample'] = report['original_sfreq'] > cfg.target_sfreq * 1.05
    report['needs_highpass'] = report['current_highpass'] < cfg.highpass_hz - 0.05
    report['needs_lowpass'] = report['current_lowpass'] > cfg.lowpass_hz + 1.0
    return report


def smart_preprocess(raw, cfg: PipelineConfig):
    """Apply only the preprocessing that is needed (or forced). Returns (raw, applied, skipped, report).

    Order (the common standard, e.g. MNE and EEGLAB guidance): keep EEG channels -> line-noise notch -> band-pass ->
    resample -> interpolate bad channels -> average reference. Filters run at the original sampling rate, so the
    resampling step never aliases anything above the new Nyquist frequency and the notch frequency is always valid;
    interpolation comes before the average reference so a bad channel never contaminates the reference.
    """
    report = inspect_preprocessing(raw, cfg)
    applied: List[str] = []
    skipped: List[str] = []
    modes = cfg.preprocessing_mode

    log.info("Detected: %.0f Hz, filters %.1f-%.1f Hz, %d bad channel(s), custom ref: %s",
             report['original_sfreq'], report['current_highpass'], report['current_lowpass'],
             report['n_bads'], 'yes' if report['has_custom_ref'] else 'no')
    if report['line_freq']:
        log.info("Line noise at %.0f Hz: %s (ratio %.1fx)", report['line_freq'],
                 'PRESENT' if report['line_noise_present'] else 'clean', report['line_ratio'])

    # Step 1: pick EEG
    if modes.get('pick_eeg', 'always') == 'always':
        raw.pick_types(eeg=True)
        applied.append(f"Picked EEG only ({len(raw.ch_names)} channels)")

    # Step 2: notch filter
    mode = modes.get('notch', 'auto')
    if mode in ('50', '60'):
        notch_freq, do_it = float(mode), True
    elif mode == 'always':
        notch_freq, do_it = (report['line_freq'] or 50.0), True
    elif mode == 'skip':
        notch_freq, do_it = None, False
    else:
        notch_freq = report['line_freq']
        do_it = report['line_noise_present'] and notch_freq is not None
    if do_it and notch_freq is not None and notch_freq >= raw.info['sfreq'] / 2.0:
        skipped.append(f"Notch ({notch_freq:.0f} Hz is not below half the sampling rate)")
    elif do_it and notch_freq is not None:
        try:
            raw.notch_filter(freqs=[notch_freq], fir_design='firwin', verbose=False)
            applied.append(f"Notch filter at {notch_freq:.0f} Hz")
        except Exception as e:  # noqa: BLE001
            log.warning("Notch failed: %s", e)
    elif report['line_freq']:
        skipped.append(f"Notch (no {report['line_freq']:.0f} Hz peak)")
    else:
        skipped.append("Notch (no line noise detected)")

    # Step 3: band-pass filter
    mode = modes.get('bandpass', 'auto')
    do_it = (mode == 'always') or (mode == 'auto' and (report['needs_highpass'] or report['needs_lowpass']))
    if do_it:
        try:
            raw.filter(cfg.highpass_hz, cfg.lowpass_hz, fir_design='firwin', verbose=False)
            applied.append(f"Band-pass {cfg.highpass_hz:g}-{cfg.lowpass_hz:g} Hz")
        except Exception as e:  # noqa: BLE001
            log.warning("Band-pass failed: %s", e)
    else:
        skipped.append(f"Band-pass (already {report['current_highpass']:.1f}-{report['current_lowpass']:.1f} Hz)")

    # Step 4: resample
    mode = modes.get('resample', 'auto')
    do_it = (mode == 'always') or (mode == 'auto' and report['needs_resample'])
    if do_it and raw.info['sfreq'] != cfg.target_sfreq:
        try:
            raw.resample(cfg.target_sfreq, verbose=False)
            applied.append(f"Resampled {report['original_sfreq']:.0f} -> {cfg.target_sfreq:g} Hz")
        except Exception as e:  # noqa: BLE001
            log.warning("Resample failed: %s", e)
    elif not report['needs_resample']:
        skipped.append(f"Resampling (already {report['original_sfreq']:.0f} Hz)")

    # Step 5: interpolate bad channels
    mode = modes.get('interpolate_bads', 'auto')
    do_it = (mode == 'always') or (mode == 'auto' and report['n_bads'] > 0)
    if do_it and report['n_bads'] > 0:
        try:
            n_bads = report['n_bads']
            raw.interpolate_bads(verbose=False)
            applied.append(f"Interpolated {n_bads} bad channels")
        except Exception as e:  # noqa: BLE001
            log.warning("Interpolation failed: %s", e)
    else:
        skipped.append("Bad channel interpolation (none marked or disabled)")

    # Step 6: re-reference
    mode = modes.get('rereference', 'auto')
    do_it = (mode == 'always') or (mode == 'auto' and not report['has_custom_ref'])
    if do_it:
        try:
            raw.set_eeg_reference('average', projection=False, verbose=False)
            applied.append("Average reference applied")
        except Exception as e:  # noqa: BLE001
            log.warning("Re-reference failed: %s", e)
    else:
        skipped.append("Re-reference (custom reference already set)")

    # Step 7 (opt-in, 1.14.0): repair short high-amplitude bursts with ASR, before ICA
    if getattr(cfg, "asr", False):
        _apply_asr(raw, cfg, applied, skipped)

    # Step 8 (opt-in, Update 15): remove eye components with ICA, after the data are filtered, interpolated and re-referenced
    if getattr(cfg, "ica", False):
        _apply_ica(raw, cfg, applied, skipped)

    for s in applied:
        log.info("  applied: %s", s)
    for s in skipped:
        log.info("  skipped: %s", s)
    return raw, applied, skipped, report


def _apply_asr(raw, cfg, applied: List[str], skipped: List[str]) -> None:
    from . import asr as _asr
    try:
        import mne
        picks = mne.pick_types(raw.info, eeg=True, exclude=[])
        X = raw.get_data(picks=picks)
        Xr, rep = _asr.clean_bursts(X, float(raw.info["sfreq"]), cutoff=cfg.asr_cutoff, max_removed=cfg.asr_max_removed)
    except Exception as e:  # noqa: BLE001
        log.warning("ASR failed: %s", e)
        skipped.append(f"ASR (failed: {e})")
        return
    if rep["skipped"]:
        skipped.append(f"ASR ({rep['skipped']})")
        return
    if rep["windows_modified"] == 0:
        applied.append(f"ASR ran: no burst found in {rep['windows']} windows, data unchanged")
        return
    try:
        raw.apply_function(lambda _d: Xr, picks=picks, channel_wise=False, verbose=False)
    except Exception:  # noqa: BLE001
        raw._data[picks, :] = Xr
    frac = rep["windows_modified"] / max(rep["windows"], 1)
    note = " (more than 30 % of the windows: the data may be very noisy or the cutoff too low)" if frac > 0.3 else ""
    applied.append(f"ASR repaired {rep['windows_modified']} of {rep['windows']} windows ({100 * frac:.1f} %, "
                   f"{100 * rep['variance_removed_frac']:.1f} % of the variance){note}")


def _apply_ica(raw, cfg, applied: List[str], skipped: List[str]) -> None:
    from . import ica as _ica
    try:
        import mne
        picks = mne.pick_types(raw.info, eeg=True, exclude=[])
        names = [raw.ch_names[i] for i in picks]
        X = raw.get_data(picks=picks)
        Xr, rep = _ica.remove_eye_components(
            X, names, variance=cfg.ica_variance, frontal_ratio=cfg.ica_frontal_ratio, kurtosis=cfg.ica_kurtosis,
            max_remove=cfg.ica_max_remove)
    except Exception as e:  # noqa: BLE001
        log.warning("ICA failed: %s", e)
        skipped.append(f"ICA (failed: {e})")
        return
    if rep["skipped"]:
        skipped.append(f"ICA ({rep['skipped']})")
        return
    if not rep["removed"]:
        applied.append(f"ICA ran ({rep['n_components']} components): no eye component found, data unchanged")
        return
    try:
        raw.apply_function(lambda _d: Xr, picks=picks, channel_wise=False, verbose=False)
    except Exception:  # noqa: BLE001
        raw._data[picks, :] = Xr
    sc = {d["component"]: d for d in rep["scores"]}
    det = "; ".join(f"IC{i}: frontal {sc[i]['frontal_ratio']}x, kurtosis {sc[i]['kurtosis']}" for i in rep["removed"])
    applied.append(f"ICA removed {len(rep['removed'])} eye component(s) of {rep['n_components']} ({det})")


# ═══════════════════════════════════════════════════════════════════════
#  Subject loading and epoching
# ═══════════════════════════════════════════════════════════════════════
def load_subject(unit_key: str, structure: dict, cfg: PipelineConfig):
    """Load + smart-preprocess one analysis unit (the recording chosen by select_units).

    Returns (raw, info_dict) or (None, {'error': reason}).
    """
    files = structure['file_map'].get(unit_key, [])
    if not files:
        return None, {'error': 'no recording'}
    info = files[0]
    log.info("Loading %s (%s)", os.path.basename(info['file_path']), info['format'])
    try:
        raw = read_raw_file(info['file_path'], preload=True)
    except Exception as e:  # noqa: BLE001
        return None, {'error': str(e)}
    ch = analyze_channels(raw)
    log.info("%d channels (%d EEG), %.0f Hz, %.1f s", ch['n_channels'], ch['n_eeg_channels'],
             ch['sampling_rate'], ch['duration_seconds'])
    raw, applied, skipped, report = smart_preprocess(raw, cfg)
    return raw, {'file': info['file_path'], 'applied': applied, 'skipped': skipped,
                 'report': report, 'channels_in_file': ch['n_channels']}


def create_epochs_from_raw(raw, cfg: PipelineConfig):
    """Fixed-length epochs with original channel metadata. Returns (epochs, data) or (None, None).

    reject_epoch_uv uses an absolute-peak criterion (|amplitude| > threshold), as in the fixed script.
    """
    import mne
    duration = float(cfg.epoch_duration)
    if duration <= 0:
        raise ValueError("Epoch duration must be > 0 seconds")
    sfreq = float(raw.info['sfreq'])
    if int(round(duration * sfreq)) < 1:
        raise ValueError("Epoch duration is shorter than one sample")
    try:
        epochs = mne.make_fixed_length_epochs(
            raw, duration=duration, preload=True,
            reject_by_annotation=False, proj=False, verbose='ERROR')
    except Exception as e:  # noqa: BLE001
        log.warning("Epoch creation failed: %s", e)
        return None, None
    if len(epochs) == 0:
        return None, None

    if cfg.reject_epoch_uv is not None:
        try:
            n_before = len(epochs)
            peak_uv = np.max(np.abs(epochs.get_data()), axis=(1, 2)) * 1e6
            bad = np.flatnonzero(peak_uv > float(cfg.reject_epoch_uv))
            if len(bad):
                epochs.drop(bad, reason='ABS_PEAK', verbose='ERROR')
            log.info("Epoch rejection (|peak| > %g µV): %d -> %d kept",
                     cfg.reject_epoch_uv, n_before, len(epochs))
        except Exception as e:  # noqa: BLE001
            log.warning("Epoch rejection failed: %s", e)
    if len(epochs) == 0:
        return None, None
    return epochs, epochs.get_data()
