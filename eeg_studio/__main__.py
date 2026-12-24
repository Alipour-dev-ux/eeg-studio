"""python -m eeg_studio  (or the `eeg-studio` command) starts the graphical program."""
import sys

from .gui.app import run

if __name__ == "__main__":
    sys.exit(run())
