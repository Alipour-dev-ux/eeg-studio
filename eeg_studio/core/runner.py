"""
EEG Studio - pipeline execution.

process_subject  : everything for ONE subject (load -> preprocess -> epochs -> features ->
                   connectivity -> graph -> save). Runs in-process or in a worker process.
PipelineRunner   : chooses subjects, skips finished ones (resume), schedules workers,
                   forwards events to a callback, merges the final tables.
"""
from __future__ import annotations

import datetime as _dt
import json
import logging
import multiprocessing as mp
import os
import queue as _queue
import shutil
import sys
import threading
import time
import traceback
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from typing import Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from . import results as R
from .config import PipelineConfig, UPDATE9_CONNECTIVITY
from .channels import audit_channels, channel_set_key, describe, restrict_channels, write_audit
from .connectivity import compute_connectivity_mne, pn_eeg_plv
from .dataset import (create_epochs_from_raw, detect_folder_structure, load_subject, select_units, units_from_files)
from .graph import compute_graph_selected
from .notes import config_notes
from .measures import (SINGLE_CHANNEL_BY_KEY, _build_dispatch, run_single_channel_measures)

Emit = Callable[[dict], None]
LOGGER_NAME = "eeg_studio"


class Cancelled(Exception):
    pass


class _ProgressGate:
    """Limit progress events: at most one per `min_interval` seconds, plus every stage change and completion.

    Thousands of tiny updates per second used to flood the GUI thread when several workers were running.
    """

    def __init__(self, min_interval: float = 0.25):
        self._min = min_interval
        self._last_t = -1e9
        self._last_f = -1.0
        self._stage = None

    def allow(self, fraction: float, stage: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        if stage != self._stage or fraction >= 1.0 or (fraction > self._last_f and now - self._last_t >= self._min):
            self._stage, self._last_t, self._last_f = stage, now, fraction
            return True
        return False


# ═══════════════════════════════════════════════════════════════════════
#  Logging bridge: every log record of the core becomes an event
# ═══════════════════════════════════════════════════════════════════════
class _EmitHandler(logging.Handler):
    def __init__(self, emit: Emit, subject: str):
        super().__init__(level=logging.INFO)
        self._emit, self._subject = emit, subject

    def emit(self, record: logging.LogRecord) -> None:  # noqa: D401
        try:
            self._emit({"type": "log", "level": record.levelname, "subject": self._subject,
                        "message": record.getMessage()})
        except Exception:  # noqa: BLE001
            pass


def _pick_graph_matrix(mats: Dict[str, np.ndarray], source: str):
    mne_keys = [k for k in ("PLI", "wPLI", "Imaginary_Coherence") if k in mats]
    if source == "auto":
        if "PLI" in mats:
            return "PLI", mats["PLI"]
        return (mne_keys[0], mats[mne_keys[0]]) if mne_keys else (None, None)
    key = {"pli": "PLI", "wpli": "wPLI", "imcoh": "Imaginary_Coherence", "plv": "PLV_pn_eeg",
           "coh": "Coherence", "wpli_deb": "wPLI_debiased", "aec": "AEC_orth",
           "mi": "MI", "sl": "Sync_Likelihood", "pdc": "PDC_sym"}[source]
    return (key, mats[key]) if key in mats else (None, None)


def _select_channel_indices(ch_names: List[str], cfg: PipelineConfig) -> List[int]:
    if cfg.channels:
        wanted = [c.strip() for c in cfg.channels if c.strip()]
        idx = [i for i, n in enumerate(ch_names) if n in set(wanted)]
        missing = [c for c in wanted if c not in ch_names]
        if missing:
            logging.getLogger("eeg_studio.runner").warning(
                "Channels not found in recording: %s", ", ".join(missing))
        return idx
    if cfg.max_channels and cfg.max_channels > 0:
        return list(range(min(len(ch_names), cfg.max_channels)))
    return list(range(len(ch_names)))


# ═══════════════════════════════════════════════════════════════════════
#  One subject
# ═══════════════════════════════════════════════════════════════════════
def process_subject(sid: str, structure: dict, cfg_dict: dict, out_dir: str,
                    emit: Emit, cancel, channel_list: Optional[List[str]] = None) -> dict:
    """Compute everything for one analysis unit (subject + condition) and commit it atomically.

    `sid` is the unit id (see dataset.unit_id); structure["unit"] carries the real subject id and condition.
    channel_list: the common healthy channel set (None = use the recording's own channels).
    Returns a status dict.
    """
    cfg = PipelineConfig.from_dict(cfg_dict)
    root_logger = logging.getLogger(LOGGER_NAME)
    root_logger.setLevel(logging.INFO)
    handler = _EmitHandler(emit, sid)
    root_logger.addHandler(handler)
    log = logging.getLogger("eeg_studio.runner")
    t0 = time.time()
    unit = structure.get("unit") or {"subject": sid, "condition": ""}
    subject, condition = unit["subject"], unit.get("condition", "") or "unspecified"

    def check():
        if cancel is not None and cancel.is_set():
            raise Cancelled()

    gate = _ProgressGate()

    def progress(frac: float, stage: str):
        frac = float(min(max(frac, 0.0), 1.0))
        if gate.allow(frac, stage):
            emit({"type": "progress", "subject": sid, "fraction": frac, "stage": stage})

    tmp = R.part_dir(out_dir, sid) + ".partial"
    try:
        emit({"type": "status", "subject": sid, "state": "running", "message": ""})
        os.makedirs(R.parts_root(out_dir), exist_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)

        # ── load + preprocess ─────────────────────────────────────
        progress(0.01, "loading")
        raw, info = load_subject(sid, structure, cfg)
        if raw is None:
            raise RuntimeError(info.get("error", "could not load subject"))
        check()
        if channel_list:
            n_before = len(raw.ch_names)
            raw = restrict_channels(raw, channel_list)
            log.info("Using the common channel set: %d of %d channels", len(raw.ch_names), n_before)
        progress(0.08, "epoching")
        epochs, data = create_epochs_from_raw(raw, cfg)
        if epochs is None:
            raise RuntimeError("no usable epochs (recording shorter than one epoch, or all rejected)")
        sfreq = float(raw.info["sfreq"])
        ch_names = list(raw.ch_names)
        if getattr(cfg, "csd", False):
            from .spatial import apply_csd
            pos = np.array([c["loc"][:3] for c in raw.info["chs"]], float)
            if not np.all(np.isfinite(pos)) or np.any(np.linalg.norm(pos, axis=1) < 1e-6):
                raise RuntimeError("CSD needs electrode positions for every channel; this recording has none (set a montage first, "
                                   "or switch 'Current source density' off).")
            data = apply_csd(data, pos)
            log.info("Current source density applied (spherical spline); amplitudes are now in V/m^2 scale, not volts")
        n_ch, n_ep_total = len(ch_names), data.shape[0]
        log.info("%d channels, %d epochs of %.1f s at %.0f Hz", n_ch, n_ep_total, cfg.epoch_duration, sfreq)
        summary: Dict[str, object] = {"subject": subject, "condition": condition, "unit": sid}

        # ── single-channel measures (epoch x channel) ─────────────
        has_epoch_level = False
        summary_timings: dict = {}
        feat_cols: List[str] = []
        ch_idx = _select_channel_indices(ch_names, cfg)
        ep_idx = list(range(n_ep_total if cfg.max_epochs <= 0 else min(n_ep_total, cfg.max_epochs)))
        summary.update({"n_epochs_total": n_ep_total, "n_epochs_used": len(ep_idx),
                        "n_channels_features": len(ch_idx), "n_channels_connectivity": n_ch})
        if cfg.enabled_single and ch_idx and ep_idx:
            enabled = [k for k in cfg.enabled_single if k in SINGLE_CHANNEL_BY_KEY]
            dispatch = _build_dispatch(sfreq)
            errors: dict = {}
            measure_times: dict = {}
            rows = []
            total = len(ep_idx) * len(ch_idx)
            log.info("Single-channel: %d measure(s) x %d epoch(s) x %d channel(s)",
                     len(enabled), len(ep_idx), len(ch_idx))
            done = 0
            for e in ep_idx:
                for c in ch_idx:
                    check()
                    feats = run_single_channel_measures(data[e, c, :], sfreq, enabled, errors, dispatch, measure_times)
                    rows.append({"subject": subject, "condition": condition, "epoch": e, "channel": ch_names[c],
                                 **feats})
                    done += 1
                    progress(0.10 + 0.75 * done / total, "features")
            summary_timings = {k: [round(v[0], 3), v[1]] for k, v in measure_times.items()}
            for k, (cnt, msg) in errors.items():
                log.warning("Measure '%s' failed %d time(s); first error: %s", k, cnt, msg)
            df = pd.DataFrame(rows)
            ordered = [col for key in enabled for col in SINGLE_CHANNEL_BY_KEY[key].outputs if col in df.columns]
            feat_cols = ordered + [c for c in df.columns if c not in ordered and c not in R.ID_COLS]
            df = df[list(R.ID_COLS) + feat_cols]
            clean = df.copy()
            clean[feat_cols] = clean[feat_cols].replace([np.inf, -np.inf], np.nan)
            for col in feat_cols:                      # mean of finite values, as in the fixed script
                v = clean[col].mean()
                summary[col] = float(v) if np.isfinite(v) else np.nan
            ch_df = clean.groupby(["subject", "condition", "channel"], sort=False)[feat_cols].mean().reset_index()
            if "Alpha_Log_Power" in ch_df.columns:
                from .extras import frontal_alpha_asymmetry
                summary.update(frontal_alpha_asymmetry(dict(zip(ch_df["channel"], ch_df["Alpha_Log_Power"]))))
                from .extras import asymmetry_pairs
                summary.update(asymmetry_pairs(dict(zip(ch_df["channel"], ch_df["Alpha_Log_Power"]))))
            ch_df.to_csv(os.path.join(tmp, "channel_summary.csv"), index=False)
            if cfg.save_epoch_level:
                df.to_csv(os.path.join(tmp, "epoch_channel.csv"), index=False)
                has_epoch_level = True
        progress(0.86, "connectivity")

        # ── connectivity ──────────────────────────────────────────
        mats: Dict[str, np.ndarray] = {}
        if cfg.enabled_connectivity:
            check()
            log.info("Connectivity (%g-%g Hz): %s", cfg.conn_fmin, cfg.conn_fmax,
                     ", ".join(cfg.enabled_connectivity))
            # With CSD on, PLI / wPLI / imaginary coherence must see the same CSD-transformed epochs
            # as every other measure (spectral_connectivity_epochs accepts a plain array + sfreq).
            conn_input = data if getattr(cfg, "csd", False) else epochs
            conn, mats = compute_connectivity_mne(conn_input, sfreq, cfg.enabled_connectivity,
                                                  cfg.conn_fmin, cfg.conn_fmax)
            summary.update(conn)
            if "plv_pn_eeg" in cfg.enabled_connectivity:
                try:
                    val, plv_mat = pn_eeg_plv(data, sfreq, cfg.conn_fmin, cfg.conn_fmax, cfg.plv_mode)
                    summary["PLV_pn_eeg"] = val
                    mats["PLV_pn_eeg"] = plv_mat
                except Exception as e:  # noqa: BLE001
                    log.warning("pn_eegPLV failed: %s", e)
                    summary["PLV_pn_eeg"] = np.nan
            extra = [k for k in cfg.enabled_connectivity if k in ("coh", "wpli_debiased", "aec_orth", "pac") + UPDATE9_CONNECTIVITY]
            if extra:
                from . import connectivity_extra as CX
                fmn, fmx = cfg.conn_fmin, cfg.conn_fmax
                for k, name, fn in (("coh", "Coherence", CX.coherence_matrix), ("wpli_debiased", "wPLI_debiased", CX.wpli_debiased_matrix),
                                    ("aec_orth", "AEC_orth", CX.aec_orth_matrix)):
                    if k in extra:
                        try:
                            m = fn(data, sfreq, fmn, fmx)
                            iu = np.triu_indices(m.shape[0], k=1)
                            summary[name] = float(np.mean(m[iu]))
                            mats[name] = np.clip(m, 0.0, 1.0) if k != "coh" else m   # negative debiased / AEC values are not valid graph weights
                        except Exception as e:  # noqa: BLE001
                            log.warning("%s failed: %s", name, e)
                            summary[name] = np.nan
                u9 = [k for k in extra if k in UPDATE9_CONNECTIVITY]
                if u9:
                    from . import connectivity_more as CM
                    sm, mm = CM.compute_more(data, sfreq, fmn, fmx, u9, log)
                    summary.update(sm)
                    mats.update(mm)
                if "pac" in extra:
                    try:
                        mi = CX.pac_modulation_index(data, sfreq)
                        summary["PAC_MI"] = float(np.mean(mi))
                    except Exception as e:  # noqa: BLE001
                        log.warning("PAC failed: %s", e)
                        summary["PAC_MI"] = np.nan
        if cfg.conn_summaries and mats:
            from .conn_summaries import summarise
            summary.update(summarise(mats, list(ch_names)))
        progress(0.93, "graph")

        # ── graph ─────────────────────────────────────────────────
        if cfg.enabled_graph:
            check()
            key, mat = _pick_graph_matrix(mats, cfg.graph_source)
            if mat is None:
                log.warning("Graph metrics skipped: source '%s' is not available "
                            "(enable the matching connectivity measure).", cfg.graph_source)
            else:
                log.info("Graph metrics on %s (keep top %.0f%% of edges)", key, 100 - cfg.graph_threshold_pct)
                summary.update(compute_graph_selected(mat, n_ch, cfg.enabled_graph, cfg.graph_threshold_pct))

        # ── matrices + meta (meta last = completion marker) ───────
        has_matrices = False
        if cfg.save_matrices and mats:
            np.savez_compressed(os.path.join(tmp, "matrices.npz"),
                                channels=np.array(ch_names), **mats)
            has_matrices = True
        try:
            from .manifest import peak_memory_mb as _peak
            peak_mb = _peak()
        except Exception:  # noqa: BLE001 - never let reporting fail a recording
            peak_mb = None
        meta = {"subject": subject, "condition": condition, "unit": sid, "status": "ok",
                "measure_seconds": summary_timings, "peak_memory_mb": peak_mb,
                "fingerprint": cfg.fingerprint(), "channel_set": channel_set_key(channel_list),
                "channels": ch_names, "sfreq_hz": sfreq,
                "seconds": round(time.time() - t0, 2), "summary": summary,
                "has_epoch_level": has_epoch_level, "has_matrices": has_matrices,
                "preprocessing": {"file": info.get("file"), "applied": info.get("applied"),
                                  "skipped": info.get("skipped")},
                "finished": _dt.datetime.now().isoformat(timespec="seconds")}
        with open(os.path.join(tmp, R.META), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2, default=str)
        R.commit_part(out_dir, sid, tmp)
        progress(1.0, "done")
        return {"subject": sid, "status": "ok", "seconds": meta["seconds"], "message": "",
                "applied": info.get("applied") or [],
                "measure_seconds": summary_timings, "peak_memory_mb": peak_mb, "sfreq_hz": sfreq}

    except Cancelled:
        shutil.rmtree(tmp, ignore_errors=True)
        return {"subject": sid, "status": "cancelled", "seconds": round(time.time() - t0, 2), "message": ""}
    except Exception as e:  # noqa: BLE001
        shutil.rmtree(tmp, ignore_errors=True)
        log.error("Failed: %s", e)
        log.info("Traceback: %s", traceback.format_exc().strip().replace("\n", " | "))
        return {"subject": sid, "status": "failed", "seconds": round(time.time() - t0, 2),
                "message": f"{type(e).__name__}: {e}"}
    finally:
        root_logger.removeHandler(handler)


def _process_subject_mp(sid, structure, cfg_dict, out_dir, q, cancel, channel_list=None):
    """Entry point executed inside worker processes (queue proxy -> emit)."""
    return process_subject(sid, structure, cfg_dict, out_dir, q.put, cancel, channel_list)


# ═══════════════════════════════════════════════════════════════════════
#  Scheduler
# ═══════════════════════════════════════════════════════════════════════
class PipelineRunner:
    """Run the pipeline for the selected subjects; thread-safe cancel(); events via callback.

    Event dicts (key 'type'): log, status, progress, overall, finished.
    """

    def __init__(self, cfg: PipelineConfig, on_event: Optional[Callable[[dict], None]] = None):
        self.cfg = cfg
        self._on_event = on_event or (lambda ev: None)
        self._cancel = threading.Event()
        self._fraction: Dict[str, float] = {}
        self._total = 0
        self._last_overall = -1.0
        self._logfile = None

    # ── public ────────────────────────────────────────────────────
    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> dict:
        cfg = self.cfg
        errs = cfg.validate()
        if errs:
            raise ValueError("Invalid configuration:\n- " + "\n- ".join(errs))
        from .envcheck import problems
        env = [] if os.environ.get("EEG_STUDIO_SKIP_ENV_CHECK") else problems(cfg)   # skip flag: tests only
        if env:                      # never run for hours just to produce empty (NaN) connectivity columns
            raise RuntimeError("A required library is missing or broken:\n- " + "\n- ".join(env))
        out_dir = os.path.abspath(cfg.output_dir)
        os.makedirs(R.parts_root(out_dir), exist_ok=True)
        self._logfile = open(os.path.join(out_dir, "run.log"), "a", encoding="utf-8")
        started = _dt.datetime.now()
        try:
            return self._run(out_dir, started)
        finally:
            try:
                self._logfile.close()
            except Exception:  # noqa: BLE001
                pass

    # ── internals ─────────────────────────────────────────────────
    def _emit(self, ev: dict) -> None:
        if ev.get("type") == "progress":
            self._fraction[ev["subject"]] = ev["fraction"]
            self._on_event(ev)
            overall = sum(self._fraction.values()) / max(self._total, 1)
            if abs(overall - self._last_overall) >= 0.002 or overall >= 1.0:
                self._last_overall = overall
                self._on_event({"type": "overall", "fraction": overall})
            return
        if ev.get("type") == "log" and self._logfile:
            try:
                ts = _dt.datetime.now().strftime("%H:%M:%S")
                self._logfile.write(f"{ts} [{ev['level']}] {ev.get('subject') or '-'}: {ev['message']}\n")
                self._logfile.flush()
            except Exception:  # noqa: BLE001
                pass
        self._on_event(ev)

    def _say(self, level: str, msg: str, subject: Optional[str] = None) -> None:
        self._emit({"type": "log", "level": level, "subject": subject, "message": msg})

    def _choose_subjects(self, structure: dict) -> List[str]:
        cfg = self.cfg
        avail = structure["subjects"]
        if cfg.subjects:
            chosen = [s for s in cfg.subjects if s in avail]
            missing = [s for s in cfg.subjects if s not in avail]
            if missing:
                self._say("WARNING", f"Selected subjects not found: {', '.join(missing[:10])}")
            return chosen
        return avail if cfg.max_subjects <= 0 else avail[:cfg.max_subjects]

    def _audit(self, units: List[dict], out_dir: str) -> Optional[List[str]]:
        """Common healthy channel set over all units (None = not used / nothing could be inspected)."""
        cfg = self.cfg
        if cfg.channel_mode != "common":
            return None
        self._say("INFO", "Checking channels of every selected recording"
                          + (" (including the signal, to find flat channels)…" if cfg.channel_check_signal else "…"))
        last = [0.0]

        def prog(done, total):
            if time.monotonic() - last[0] > 2.0 or done == total:
                last[0] = time.monotonic()
                self._say("INFO", f"  channel check {done}/{total}")

        report = audit_channels(units, cfg.channel_check_signal, prog, self._cancel)
        for line in describe(report):
            self._say("WARNING" if line.startswith("Could not") else "INFO", line)
        write_audit(out_dir, report)
        if not report["n_inspected"]:
            self._say("WARNING", "No recording could be inspected; each recording will report its own error.")
            return None
        if not report["common"]:
            raise RuntimeError("No channel is present and healthy in every selected recording. "
                               + "; ".join(describe(report)[2:4]))
        if cfg.channels:
            outside = [c for c in cfg.channels if c not in report["common"]]
            if outside:
                self._say("WARNING", "Requested channel names not in the common set (ignored for single-channel "
                                     "measures): " + ", ".join(outside))
        return report["common"]

    def _run(self, out_dir: str, started: _dt.datetime) -> dict:
        cfg = self.cfg
        self._say("INFO", f"Scanning dataset: {cfg.data_path}")
        structure = detect_folder_structure(cfg.data_path)
        if structure["total_subjects"] == 0:
            raise RuntimeError("No subjects with supported EEG files were found in the dataset folder.")
        if cfg.files:                                        # explicit file selection from the Dataset page
            units, problems = units_from_files(structure, cfg.files)
            how = f"{len(cfg.files)} file(s) selected"
        else:
            subjects = self._choose_subjects(structure)
            units, problems = select_units(structure["file_map"], subjects, cfg.conditions)
            how = (f"{len(subjects)} subject(s) selected | labels: "
                   f"{', '.join(cfg.conditions) if cfg.conditions else 'all'}")
        self._say("INFO", f"Structure: {structure['structure_type']} | {structure['total_subjects']} subject(s) found "
                          f"| {how} -> {len(units)} recording(s)")
        for path, miss in structure["missing_companions"][:10]:
            self._say("WARNING", f"{os.path.basename(path)}: companion file missing ({', '.join(miss)})")
        if not units:
            raise RuntimeError("Nothing to process: no recording matches the selected subjects and condition. "
                               + "; ".join(f"{p['subject']}: {p['message']}" for p in problems[:5]))
        cfg.save(os.path.join(out_dir, "config_used.json"))
        self._units = units
        for note in config_notes(cfg):
            self._say("WARNING", note)
        for u in units:
            if u["warning"]:
                self._say("WARNING", u["warning"], u["uid"])

        results: Dict[str, dict] = {}
        self._total = len(units) + len(problems)
        for pr in problems:                                  # selected subjects without a matching recording
            results[pr["subject"]] = {"subject": pr["subject"], "status": "failed", "seconds": 0.0,
                                      "message": pr["message"]}
            self._fraction[pr["subject"]] = 1.0
            self._emit({"type": "status", "subject": pr["subject"], "state": "failed",
                        "message": pr["message"], "seconds": 0.0})

        channel_list = self._audit(units, out_dir)
        chan_key = channel_set_key(channel_list)

        todo: List[dict] = []
        for u in units:
            uid = u["uid"]
            if cfg.resume and R.is_complete(out_dir, uid, cfg, chan_key):
                results[uid] = {"subject": uid, "status": "skipped", "seconds": 0.0,
                                "message": "already completed with identical settings"}
                self._fraction[uid] = 1.0
                self._emit({"type": "status", "subject": uid, "state": "skipped",
                            "message": results[uid]["message"]})
            else:
                todo.append(u)
                self._fraction[uid] = 0.0
                self._emit({"type": "status", "subject": uid, "state": "queued", "message": ""})
        self._emit({"type": "overall", "fraction": sum(self._fraction.values()) / max(self._total, 1)})
        self._say("INFO", f"{len(todo)} recording(s) to process, "
                          f"{sum(1 for r in results.values() if r['status'] == 'skipped')} skipped (resume)")

        n_workers = max(1, min(int(cfg.n_workers), len(todo))) if todo else 1
        sub_structs = {u["uid"]: {"file_map": {u["uid"]: [u["file"]]},
                                  "unit": {"subject": u["subject"], "condition": u["condition"]}} for u in todo}
        todo_ids = [u["uid"] for u in todo]
        if todo_ids:
            if n_workers == 1:
                self._run_inline(todo_ids, sub_structs, out_dir, results, channel_list)
            else:
                self._run_pool(todo_ids, sub_structs, out_dir, results, n_workers, channel_list)

        self._say("INFO", "Merging results...")
        merged = R.merge_results(out_dir, cfg, [u["uid"] for u in units], chan_key)
        counts = {s: sum(1 for r in results.values() if r["status"] == s)
                  for s in ("ok", "failed", "skipped", "cancelled")}
        summary = {"counts": counts, "outputs": merged["files"], "n_merged": merged["n_subjects"],
                   "stale_parts_ignored": merged["stale"], "output_dir": out_dir,
                   "cancelled": self._cancel.is_set(), "subjects": results,
                   "channels": channel_list or []}
        self._write_report(out_dir, started, summary)
        self._emit({"type": "finished", "summary": summary})
        return summary

    def _run_inline(self, todo, sub_structs, out_dir, results, channel_list=None):
        for sid in todo:
            if self._cancel.is_set():
                results[sid] = {"subject": sid, "status": "cancelled", "seconds": 0.0, "message": ""}
                self._emit({"type": "status", "subject": sid, "state": "cancelled", "message": ""})
                continue
            res = process_subject(sid, sub_structs[sid], self.cfg.to_dict(), out_dir, self._emit, self._cancel,
                                  channel_list)
            results[sid] = res
            self._emit({"type": "status", "subject": sid, "state": res["status"], "message": res["message"],
                        "seconds": res["seconds"]})

    def _run_pool(self, todo, sub_structs, out_dir, results, n_workers, channel_list=None):
        # Avoid BLAS over-subscription: one math thread per worker process.
        saved = {k: os.environ.get(k) for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}
        for k in saved:
            os.environ[k] = "1"
        ctx = mp.get_context("spawn")
        try:
            with ctx.Manager() as mgr:
                q, cancel = mgr.Queue(), mgr.Event()
                with ProcessPoolExecutor(max_workers=n_workers, mp_context=ctx) as ex:
                    pending = {}
                    for sid in todo:
                        pending[ex.submit(_process_subject_mp, sid, sub_structs[sid], self.cfg.to_dict(),
                                          out_dir, q, cancel, channel_list)] = sid
                    self._say("INFO", f"Started {n_workers} worker process(es)")
                    cancel_sent = False
                    while pending:
                        self._drain(q)
                        if self._cancel.is_set() and not cancel_sent:
                            cancel.set()
                            cancel_sent = True
                            for f in list(pending):
                                f.cancel()
                        done, _ = wait(list(pending), timeout=0.2, return_when=FIRST_COMPLETED)
                        for f in done:
                            sid = pending.pop(f)
                            try:
                                if f.cancelled():
                                    res = {"subject": sid, "status": "cancelled", "seconds": 0.0, "message": ""}
                                else:
                                    res = f.result()
                            except BrokenProcessPool as e:
                                res = {"subject": sid, "status": "failed", "seconds": 0.0,
                                       "message": f"worker process crashed ({e}); possibly out of memory"}
                            except Exception as e:  # noqa: BLE001
                                res = {"subject": sid, "status": "failed", "seconds": 0.0,
                                       "message": f"{type(e).__name__}: {e}"}
                            results[sid] = res
                            self._drain(q)
                            self._emit({"type": "status", "subject": sid, "state": res["status"],
                                        "message": res["message"], "seconds": res["seconds"]})
                    self._drain(q)
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def _drain(self, q) -> None:
        while True:
            try:
                ev = q.get_nowait()
            except _queue.Empty:
                return
            except Exception:  # noqa: BLE001  (manager shut down)
                return
            if isinstance(ev, dict):
                self._emit(ev)

    def _write_report(self, out_dir: str, started: _dt.datetime, summary: dict) -> None:
        versions = {"python": sys.version.split()[0], "numpy": np.__version__, "pandas": pd.__version__}
        for mod in ("scipy", "mne", "mne_connectivity", "networkx"):
            try:
                versions[mod] = __import__(mod).__version__
            except Exception:  # noqa: BLE001
                versions[mod] = None
        manifest = None
        try:
            from . import manifest as _mf
            from .. import __version__ as _ver
            manifest = _mf.build(self.cfg, _ver, getattr(self, "_units", []), summary["subjects"],
                                 (_dt.datetime.now() - started).total_seconds(), self.cfg.fingerprint())
        except Exception as e:  # noqa: BLE001
            manifest = {"error": f"could not build the manifest: {e}"}
        report = {"manifest": manifest, "started": started.isoformat(timespec="seconds"),
                  "finished": _dt.datetime.now().isoformat(timespec="seconds"),
                  "versions": versions, "config": self.cfg.to_dict(),
                  "fingerprint": self.cfg.fingerprint(),
                  "counts": summary["counts"], "outputs": summary["outputs"],
                  "subjects": {k: {a: b for a, b in v.items() if a != "measure_seconds"}
                               for k, v in summary["subjects"].items()}}
        try:
            with open(os.path.join(out_dir, "run_report.json"), "w", encoding="utf-8") as fh:
                json.dump(report, fh, indent=2, default=str)
        except Exception:  # noqa: BLE001
            pass
