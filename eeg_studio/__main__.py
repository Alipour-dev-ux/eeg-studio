"""python -m eeg_studio  starts the graphical program."""
import sys

from .gui.app import run

if __name__ == "__main__":
    sys.exit(run())
