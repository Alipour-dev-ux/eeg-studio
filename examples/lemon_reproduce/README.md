# Reproducible example: resting-state features for LEMON subjects

This example runs EEG Studio on a subset of the public LEMON dataset (MPI Leipzig Mind-Brain-Body) and records the
runtime, so that anyone can repeat the run and compare numbers. It uses only the documented command-line runner;
the graphical application gives the same results with the same settings.

## 1. Get the data (about 55 MB per subject, preprocessed)

Download the *preprocessed* EEG archives for a few subjects from the LEMON download page:
<https://fcon_1000.projects.nitrc.org/indi/retro/MPI_LEMON/downloads/download_EEG.html>
(raw data are about 250 MB per subject). Extract the archives into one folder, for example `D:/LEMON_preprocessed`.
Read the dataset paper and the terms of use before using the data: Babayan et al. 2019, *Scientific Data*,
<https://www.nature.com/articles/sdata2018308>. Do not copy the recordings into this repository.

> The page does not describe the file names inside the archives. If the Dataset page of EEG Studio does not list
> eyes-closed (EC) and eyes-open (EO) files after scanning, tell us the real file names and we will adapt the scan.

## 2. Install and write the configuration

```
pip install -r requirements.txt
python examples/lemon_reproduce/make_config.py --data D:/LEMON_preprocessed --out D:/lemon_run --subjects 20 --condition EC --workers 2
```

This applies the preset "LEMON, preprocessed (EEGLAB .set)" (250 Hz, 1-40 Hz, no second filtering, ICA and ASR off,
because the files are already cleaned) and writes `lemon_config.json`. Read the notes it prints.

## 3. Run

```
python -m eeg_studio.cli --config lemon_config.json
```

The run is resumable: if it is interrupted, start it again and finished subjects are kept.

## 4. Outputs and benchmark

The output folder contains the feature tables, `config_used.json` (exact settings), and `run_report.json` with a manifest
(software version, platform, input file sizes, timing, peak memory, settings fingerprint). Make the benchmark table with

```
python examples/lemon_reproduce/summarize_benchmark.py D:/lemon_run
```

which writes `benchmark.md` and `benchmark.csv` next to the results. When you quote a runtime, quote the platform line,
the number of workers and the settings fingerprint with it. A run that resumed earlier work reports only the
recordings it computed itself.

## 5. What this example does not claim

It shows that a documented run can be repeated and timed. It does not validate the features (see `validation/`)
and it is not a statistical study of ageing or any other effect. Runtimes depend strongly on the computer and on the
number of channels, epochs and measures switched on.
