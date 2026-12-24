"""Headless runner:  python -m eeg_studio.cli --config my_config.json [--workers 4]"""
from __future__ import annotations

import argparse
import sys

from .core.config import PipelineConfig
from .core.runner import PipelineRunner


def _print_event(ev: dict) -> None:
    t = ev.get("type")
    if t == "log":
        sub = f"[{ev['subject']}] " if ev.get("subject") else ""
        print(f"{ev['level']:<7} {sub}{ev['message']}", flush=True)
    elif t == "status" and ev.get("state") in ("ok", "failed", "skipped", "cancelled"):
        extra = f" - {ev['message']}" if ev.get("message") else ""
        print(f"==> {ev['subject']}: {ev['state']}{extra}", flush=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="EEG Studio headless runner")
    ap.add_argument("--config", required=False, help="JSON file saved from the app (or config_used.json)")
    ap.add_argument("--data", help="override dataset folder")
    ap.add_argument("--out", help="override output folder")
    ap.add_argument("--workers", type=int, help="override number of worker processes")
    ap.add_argument("--check", action="store_true",
                    help="validate the configuration and the data folder, print a workload estimate and exit "
                         "(nothing is run or written)")
    ap.add_argument("--version", action="store_true", help="print the version and exit")
    ap.add_argument("--no-resume", action="store_true", help="recompute every subject")
    args = ap.parse_args(argv)
    if args.version:
        from . import __version__
        print(f"EEG Studio {__version__}")
        return 0

    if not args.config:
        ap.error("--config is required")
    cfg = PipelineConfig.load(args.config)
    if args.data:
        cfg.data_path = args.data
    if args.out:
        cfg.output_dir = args.out
    if args.workers:
        cfg.n_workers = args.workers
    if args.no_resume:
        cfg.resume = False
    if args.check:
        from .core import precheck
        res = precheck.check(cfg)
        print(precheck.format_report(res))
        return 0 if res["ok"] else 2
    try:
        summary = PipelineRunner(cfg, _print_event).run()
    except (ValueError, RuntimeError, FileNotFoundError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    c = summary["counts"]
    print(f"\nDone: {c['ok']} ok, {c['skipped']} skipped, {c['failed']} failed, {c['cancelled']} cancelled")
    for name, path in summary["outputs"].items():
        print(f"  {name}: {path}")
    return 1 if c["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
