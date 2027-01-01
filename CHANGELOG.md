# EEG Studio - Changelog

## 1.17.1 (event and whole-recording commands run from the repository)

- Fixed: `extras_cli` microstates, erp, ersp and hrv needed files that are not in the repository and failed from a clone. They now load recordings with the EEG Studio (MNE) loader. Options are unchanged; on a synthetic EDF with one sampling rate the outputs match the old reader to floating-point precision. A file whose channels have different sampling rates is now resampled to the highest rate (before: channels were cut to the shortest, which misaligned them).
- Validation (contributed by divyaannsh, pull request #9): HRV from an ECG channel (R peaks, HR, SDNN, RMSSD, pNN50) is checked against known answers (`tests/test_validation_hrv.py`) and compared with NeuroKit2 0.3.0 on synthetic ECG (`validation/compare_hrv.py`, `validation_results/REPORT_hrv.md`). Differences found: pNN50 is divided by the N - 1 successive differences (NeuroKit2: the N intervals), and a weak beat just below the detection threshold can be missed (3 of 9,335 beats). No feature value changed.

## 1.17.0
Includes the 1.16.3 HRV change below. No EEG feature value changed.

## 1.16.3 (HRV artefact handling; not released separately, part of 1.17.0)
Only the HRV command changed; no EEG feature value changed.

- Fixed (issue #8): one missed, extra or early beat inflated SDNN and RMSSD. Such RR intervals are now left out, and successive differences are taken only between usable neighbours. Values change only for recordings where an interval is left out.
- New HRV columns: HRV_n_RR, HRV_artefact_pct, HRV_quality (ok / check / unreliable). Unreliable results (for example a channel without ECG) are NaN.
- Fixed (pull request #7, contributed by divyaannsh): IndexError when fewer than two plausible RR intervals remained.
- Documentation (pull request #6, contributed by FolatheDuckofDuckingburg): graph-metric validation coverage.

## 1.16.2 (cross-check of the 1.8.0 measures)
No algorithm and no feature value changed.

- The measures added in 1.8.0 were compared with reference tools; results and differences are in docs/METHODS.md, the measures reference table and validation/ of the repository.
- Validation documentation: documented the existing graph-metric validation coverage in `validation/README.md`.

## 1.16.1 (formulas, shortest epoch, connectivity cross-check)
No algorithm and no feature value changed.

- Measures reference table and data_dictionary.csv: new column `formula`; the reference table also gives the shortest epoch at which each measure returns a value.
- New settings note: a selected measure that would be empty with the chosen epoch length is named (run log, `eeg-studio-cli --check`, run_report.json). Example: IAF-anchored bands need 512 samples; 2 s at 250 Hz gives 500.
- Coherence, debiased wPLI and orthogonalised AEC compared with MNE-Connectivity (same values); test added. PLV limitation stated (short FIR filter).

## 1.16.0 (scrolling pages, readable plots, connectivity columns, method documentation)
Existing feature values are computed as before; columns are only added.

- The whole Run page and the Results page scroll.
- Results plots: values shown under the pointer; a details panel states what is shown and the settings used; the histogram axis names what is counted.
- Fixed: "By group" showed only the first row of a group as a bar when the group had several recordings. A box plot is drawn now.
- New column `Imaginary_Coherence_abs`. Optional regional and maximum summaries per connectivity method (off by default).
- The analysed sampling rate is recorded.
- Method documentation (docs/METHODS.md), connectivity and graph measures in the reference table and data dictionary. Corrected: the Welch segment is up to 4 s.
- Known-answer tests for the connectivity measures that run without MNE.

## 1.15.3 (peak memory on Windows, settings notes, duplicate files)
No algorithm and no feature value changed.

- Fixed: on Windows the run manifest did not record peak memory.
- Fixed: a recording left out because another file has the same subject and condition is now named in the log and in run_report.json.
- Settings notes in the log, in `eeg-studio-cli --check` and in run_report.json.
- `python -m eeg_studio`; install hint when PySide6 is missing; packaging metadata.

## 1.15.2 (more file formats, one preset for all measures)
- Also reads EGI (.mff, .egi), Curry (.cdt), NeuroElectrics (.nedf), eXimia (.nxe) and Persyst (.lay) through MNE.
- The Preset box covers all three measure tabs.
- LEMON reproduction example; build and release workflows; issue and pull-request templates.

## 1.15.1 (fix)
- The search box on the Measures page filters all three tabs.

## 1.15.0 (run documentation, command-line check, packaging)
- run_report.json records hardware, worker memory and per-measure timing; manifest input list fixed.
- `data_dictionary.csv`, measures reference table, `eeg-studio-cli --check`, `pip install` support.

## 1.14.0 (ASR, run manifest, presets, fixes)
- Optional ASR burst repair (off by default), run manifest and benchmark, dataset presets, How to cite.
- Fixed: orthogonalised AEC of an exact duplicate channel gave 0.44 instead of 0. Hjorth mobility unit documented as rad/s.

## 1.13.0 (ICA, PCA of features)
- Optional eye-artefact removal with ICA (off by default); PCA of the feature table.

## 1.12.0 (feature selection and categories)
- Select all / clear on every tab; connectivity and graph categories.

## 1.10.1 (fixes)
- Current source density now reaches every connectivity measure; dropping a recording unticks every file of that subject and label.

## 1.9.0 (channel review, preprocessing order, connectivity display)
- Channel review by quality; preprocessing order corrected (earlier results are recomputed on resume); connectivity_edges.csv and connectivity plots; plot export; text size.

## 1.8.0 (spectral, connectivity, graph, complexity and spatial methods)
- Opt-in: multitaper, specparam, IAF-anchored bands, DWT, EMD; further entropy, fractal and nonlinear measures; directed and information connectivity; more graph metrics and NBS; current source density, ERSP/ITPC, HRV.

## 1.4.0 (additional measures)
- Sample, permutation and multiscale entropy, log band power, asymmetry; coherence, debiased wPLI, orthogonalised AEC, phase-amplitude coupling; ERP, ERD/ERS and microstates on the command line.
