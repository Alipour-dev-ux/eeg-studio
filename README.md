# EEG Studio: Feature Extraction

A desktop program (Windows) and Python package for **batch extraction of EEG features** without writing code: 43 single-channel measures (116 output columns: spectral, entropy/complexity, fractal, nonlinear, time-domain), 16 connectivity methods, graph metrics (20 columns) with Network-Based Statistic, PCA of the feature table, ERP/ERD, microstates, FAA, optional current source density (CSD) and HRV from an ECG channel. Runs in parallel over subjects, saves results incrementally and can resume.

> Status: version 1.15.2. Many measures are checked against known answers and independent implementations (antropy, NeuroKit2, MNE-Connectivity); see [validation/](validation/README.md) for what passed, what differs by definition, and the documented limitations (for example the Hurst estimator on short epochs and the correlation dimension of very smooth signals). Not a medical device; for research use.

## Install
Python 3.11 or newer, 64-bit (tested in CI on 3.11, 3.12 and 3.13). The libraries are installed automatically by pip:
```
python -m pip install .            # command-line runner and measures (no window)
python -m pip install ".[gui]"     # plus the graphical program (PySide6)
python -m pip install ".[gui,optional]"   # plus specparam and shap (each only needed for one method)
```
Run these inside the downloaded source folder. Or, without installing the package, `python -m pip install -r requirements.txt` (and `requirements-optional.txt`). Each release also carries a wheel and a source archive, attached automatically to the GitHub Release.
Windows users can also use the installer package of the full EEG Studio suite (Hub, Data Quality Checker, Prediction Lab).

## Use
Graphical program (needs the `gui` extra):
```
eeg-studio          # or: python -m eeg_studio
```
Check a settings file and the data folder first, without running anything (also gives a run-time estimate):
```
eeg-studio-cli --config my_config.json --check
```
Headless (batch, e.g. on a server), with a settings file saved from the program:
```
eeg-studio-cli --config my_config.json --data <dataset folder> --out <output folder> --workers 4
```
Input formats (through MNE-Python): .set + .fdt, .vhdr/.eeg/.vmrk, .edf, .bdf, .fif, .gdf, .cnt. Also EGI (.mff folder, .egi), Curry (.cdt), NeuroElectrics (.nedf), eXimia (.nxe) and Persyst (.lay); these newer readers were tested with synthetic files only, so please try one recording of your format and report problems. Folders are scanned recursively; subject and label (for example EC/EO) are detected from the file names.

## What it does to your data
See [docs/PREPROCESSING_BOUNDARY.md](docs/PREPROCESSING_BOUNDARY.md). In short: optional notch, band-pass, resampling, bad-channel interpolation and average reference, optional ICA removal of blink-like components (off by default), then epoching; no ASR and no heartbeat or muscle removal, so give it data already cleaned of those.

## Tests
```
python -m pip install -e ".[dev]"       # or: python -m pip install -r requirements-dev.txt
python -m pytest -q
```
The tests use synthetic signals with known answers and a fake MNE layer for the runner. Continuous integration runs them on Windows and Linux (Python 3.11 and 3.12).

## Cite
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25130055.svg)](https://doi.org/10.5281/zenodo.25130055)

Author: Mohammad T. Alipour ([ORCID 0009-0006-0437-2655](https://orcid.org/0009-0006-0437-2655)). See [CITATION.cff](CITATION.cff) for how to cite. The user guide is [docs/EEG_Studio_Guide_en.pdf](docs/EEG_Studio_Guide_en.pdf) and the table of the 43 single-channel measures (definition, default parameter, reference) is [docs/EEG_Studio_measures_reference.csv](docs/EEG_Studio_measures_reference.csv). Version history: [CHANGELOG.md](CHANGELOG.md).

## Licence
MIT, see [LICENSE](LICENSE).
