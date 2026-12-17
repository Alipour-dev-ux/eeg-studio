"""python -m eeg_studio  (or the `eeg-studio` command) starts the graphical program."""
import sys


def main() -> int:
    try:
        import PySide6  # noqa: F401
    except ImportError:
        print("The graphical program needs PySide6. Install it with:  python -m pip install \"eeg-studio[gui]\"\n"
              "(from a source folder:  python -m pip install \".[gui]\").\n"
              "For batch runs without a window use the command-line runner:  eeg-studio-cli --help",
              file=sys.stderr)
        return 2
    from .gui.app import run
    return run()


if __name__ == "__main__":
    sys.exit(main())
