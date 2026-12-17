"""Write a ready-to-run EEG Studio configuration for the LEMON example.

    python examples/lemon_reproduce/make_config.py --data D:/LEMON_preprocessed --out D:/lemon_run --subjects 20

The settings come from the dataset preset in eeg_studio/presets.py (a starting point, see its notes);
nothing else is changed, so the run uses the same algorithms as the graphical application.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from eeg_studio import presets  # noqa: E402
from eeg_studio.core.config import PipelineConfig  # noqa: E402

DEFAULT_PRESET = "LEMON, preprocessed (EEGLAB .set)"


def build_config(data: str, out: str, subjects: int = 20, condition: str = "EC", workers: int = 2,
                 preset: str = DEFAULT_PRESET, max_epochs: int = 0, max_channels: int = 0) -> PipelineConfig:
    cfg = PipelineConfig()
    cfg.data_path = data
    cfg.output_dir = out
    presets.apply(cfg, preset)
    cfg.conditions = [condition] if condition else []
    cfg.max_subjects = int(subjects)
    cfg.max_epochs = int(max_epochs)       # 0 = all epochs
    cfg.max_channels = int(max_channels)   # 0 = all channels
    cfg.n_workers = int(workers)
    cfg.resume = True
    return cfg


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="folder with the LEMON recordings")
    ap.add_argument("--out", required=True, help="output folder")
    ap.add_argument("--subjects", type=int, default=20, help="number of subjects (0 = all); default 20")
    ap.add_argument("--condition", default="EC", help="EC, EO or empty for both; default EC")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--preset", default=DEFAULT_PRESET, choices=presets.names())
    ap.add_argument("--config", default="lemon_config.json", help="where to write the configuration")
    a = ap.parse_args(argv)
    cfg = build_config(a.data, a.out, a.subjects, a.condition, a.workers, a.preset)
    cfg.save(a.config)
    print(f"Wrote {a.config}")
    print("Notes for this preset:")
    for n in presets.PRESETS[a.preset]["notes"]:
        print("  -", n)
    print(f"\nNext:  python -m eeg_studio.cli --config {a.config}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
