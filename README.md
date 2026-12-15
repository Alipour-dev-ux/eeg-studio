# EEG Studio: Feature Extraction

A desktop program (Windows) and Python package for **batch extraction of EEG features** without writing code: 43 single-channel measures (116 output columns: spectral, entropy/complexity, fractal, nonlinear, time-domain), 16 connectivity methods, graph metrics (20 columns) with Network-Based Statistic, PCA of the feature table, ERP/ERD, microstates, FAA, optional current source density (CSD) and HRV from an ECG channel. Runs in parallel over subjects, saves results incrementally and can resume.

> Status: version 1.13.0, under validation. A comparison with reference implementations (MNE-Features, MNE-Connectivity) is planned and not finished; do not treat the numbers as validated for publication yet.

## Install
Python 3.11 or 3.12 (64-bit):
```
python -m pip install -r requirements.txt
python -m pip install -r requirements-optional.txt   # optional: specparam (aperiodic), shap
```
Windows users can also use the installer package of the full EEG Studio suite (Hub, Data Quality Checker, Prediction Lab).

## Use
Graphical program:
```
python -m eeg_studio
```
Headless (batch, e.g. on a server), with a settings file saved from the program:
```
python -m eeg_studio.cli --config my_config.json --data <dataset folder> --out <output folder> --workers 4
```
Input formats (through MNE-Python): .set + .fdt, .vhdr/.eeg/.vmrk, .edf, .bdf, .fif, .gdf, .cnt. Folders are scanned recursively; subject and label (for example EC/EO) are detected from the file names.

## What it does to your data
See [docs/PREPROCESSING_BOUNDARY.md](docs/PREPROCESSING_BOUNDARY.md). In short: optional notch, band-pass, resampling, bad-channel interpolation and average reference, optional ASR burst repair and optional ICA removal of blink-like components (both off by default), then epoching; no heartbeat or muscle removal, so give it data already cleaned of those.

## Tests
```
python -m pip install -r requirements-dev.txt
python -m pytest -q
```
The tests use synthetic signals with known answers and a fake MNE layer for the runner. Continuous integration runs them on Windows and Linux (Python 3.11 and 3.12).

## Citation

If you use EEG Studio in your work, please cite it using [CITATION.cff](CITATION.cff) (GitHub shows a "Cite this repository" button on the right of the repository page). A DOI will be added after the first archived release. Version history: [CHANGELOG.md](CHANGELOG.md).

Author:
Mohammad T. Alipour 
(ORCID: https://orcid.org/0009-0006-0437-2655)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25130055.svg)](https://doi.org/10.5281/zenodo.25130055)
(https://doi.org/10.5281/zenodo.25130056)

License: MIT. EEG Studio is a research tool and is not a medical device; it must not be used for diagnosis.
## Licence
MIT, see [LICENSE](LICENSE).
