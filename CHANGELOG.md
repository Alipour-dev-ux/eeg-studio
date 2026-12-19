# EEG Studio - Changelog

## Unreleased

### Added
- `pip install .` now works: `pyproject.toml` with metadata, dependencies and extras `gui`, `optional`, `dev`. Console commands `eeg-studio` (window) and `eeg-studio-cli` (batch). `eeg-studio` prints an install hint when PySide6 is missing.
- GitHub Actions: build the source archive and wheel and install the wheel in a clean environment on Windows and Linux; attach the wheel and archive to every published Release; monthly dependency-update checks; issue and pull-request templates.
- `examples/lemon_reproduce`: configuration writer, benchmark summary and README for a repeatable run on public LEMON data. The benchmark summary falls back to the per-recording times in `run_report.json` when the manifest is missing.

### Changed
- README: status line updated (validation results, documented limitations) and install section rewritten.

### Fixed
- The run manifest in `run_report.json` failed with "stat: path should be string..." on real datasets, because it received the recording as a dictionary from the dataset scan. It now accepts both. Only the manifest part of the report was missing; feature results were not affected. Regression test added.

No algorithm was changed.

## 1.14.0 - Update 16 (validation suite, AEC fix)
Cumulative: contains Updates 2-16. Feature values are not changed, with one exception for a degenerate input (last item).

- **Validation suite (`validation/`, `tests/test_validation_*.py`).** Known-answer tests on synthetic signals, independent re-implementations written from the published definitions, and comparison with antropy, NeuroKit2 and MNE-Connectivity on synthetic and real epochs. Agreement rules were fixed in `validation/thresholds.json` before the comparisons were run; later additions are labelled. Results and known differences are in `validation/README.md`.
- **Known limitations recorded by the validation (algorithms unchanged, as in the original pipeline):** coherence is the magnitude-squared form (MNE-Connectivity's `coh` is the non-squared magnitude); the Hurst exponent from 2-s epochs is noisy and biased; the correlation dimension of a smooth sine wave is underestimated and is NaN for white noise.
- **ASR burst repair (optional, off by default), step 7, before ICA (now step 8).** Own implementation after Mullen et al. (2015) and the clean_rawdata defaults: clean reference windows, per-axis limit = median RMS + cutoff x robust SD (cutoff 20), 0.5-s windows with 50 % overlap, at most 66 % of the axes rebuilt; clean windows are unchanged. Skipped with a logged reason when there are fewer than 8 channels, non-finite data or under 30 s of clean reference. Needs a high-pass of 0.5 Hz or more. Not identical to the MATLAB code and not compared with it; tested on synthetic data with known bursts. Turning it on changes the settings fingerprint; off leaves old fingerprints unchanged.
- **Run manifest and benchmark** at the top of `run_report.json`: version, platform, fingerprint, seeds, input files (size, date, SHA-256 of the first 1 MB), steps applied, total and per-recording time, recordings per hour, workers, peak memory of the main process.
- **Dataset presets** (File menu): LEMON preprocessed, LEMON raw, CHBMP. Values from the dataset papers; the mains frequency of raw LEMON was not confirmed.
- **Help > How to cite:** version, author, ORCID, DOI, APA and BibTeX with Copy, read from CITATION.cff / about.json.
- **Documentation fix: Hjorth mobility.** With a sampling rate given, mobility is in rad/s (2*pi*f for a sine of f Hz), not Hz as the docstring said. Values are unchanged; the text now states the unit.
- **Connectivity: AEC with orthogonalisation.** A channel that is an exact copy of another left only rounding error after orthogonalisation, and dividing by its tiny SD gave a meaningless value (0.44). Such a pair now gives 0. Real recordings are not affected.
- Tests: 211 passed, 2 skipped and 1 expected failure on Windows with Python 3.15 before the ASR, manifest and preset additions; the 6 new tests for those were run in the build environment only (not on Windows). The ASR hand-over to MNE, the Qt windows and the manifest on a real run were only syntax-checked or tested without MNE.

## 1.13.0 - Update 15 (ICA, PCA of features, stability review)
Cumulative: contains Updates 2-15.

- **Eye-artefact removal with ICA (optional, off by default).** New card on the Preprocessing page, step 7: after filtering, interpolation and the average reference, before epoching. FastICA with a fixed seed; the number of components explains 99 % of the variance; a component is removed only when it is frontal (weights on Fp1, Fp2, AF7, AF8, F7 ... at least 2.5 x the average) and spiky (excess kurtosis at least 5), at most 2 per recording. These are project thresholds, adjustable on the page, not a published classifier. Heartbeat and muscle components are not recognised and ICLabel is not used. Needs a high-pass of at least 1 Hz (refused otherwise), at least 8 channels including frontal ones, and enough samples (at least 20 x k^2); otherwise the recording is left unchanged and the log says why. The log of every recording names the removed component with its scores. With ICA off nothing changes and old results keep their settings fingerprint; turning it on makes Resume recompute.
- **PCA of features (Results page, Display > Relationship).** Principal components of the features of the chosen category (all categories if none is chosen): standardised, rows with a missing value left out, scores coloured by the chosen column, scree plot with cumulative variance. Exporting the plot data also writes a `_loadings.csv`. Exploration only: not used by any later step, no p-value. PCA for prediction stays in Prediction Lab (PCR, fitted inside the training part of each fold).
- **Guide:** ICA is described in the preprocessing section, PCA in the results section, the category table follows the new categories, the methodology notes say how to report ICA, and the limits are updated.
- Tests: 130 EEG Studio tests (new: ICA on synthetic recordings with known blinks, guards, fingerprint rules, PCA). The ICA core was tested without MNE; the step that hands the data back to an MNE recording, the Preprocessing card and the Results plot were only syntax-checked (MNE and Qt are not available where this was built).

## 1.12.0 - Update 14 (feature selection, score explanations, taskbar logo)
Cumulative: contains Updates 2-14. EEG Studio's computed results are not changed.

- **Measures page, "select all":** the "Everything" preset only ticked the single-channel tab, so connectivity methods and graph metrics stayed unticked and there was no select-all there. Now: **Select all / Clear all measures (all tabs)** at the top, **Select all / Clear** on the Connectivity and Graph tabs, and **All in this category / None** on every category. The preset is renamed "Everything (single-channel tab)".
- **Categories that belong to their features:** Connectivity is grouped into phase synchrony, amplitude and spectral coupling, nonlinear / information, directed and cross-frequency; graph metrics into degree and strength, integration, segregation, centrality and hubs, and global structure. The results table, the category filter and the charts use the same categories (for example "Connectivity: phase synchrony", "Graph: centrality and hubs") instead of one big Connectivity and one big Graph group. Saved results are read with the new categories without recomputing.
- **Data Quality Checker, scores explained:** new "Explain the scores..." window (both the EEG and the table page) with, for every dimension (completeness, uniqueness, validity, consistency, accuracy, timeliness; for EEG completeness, validity, signal quality, uniqueness, consistency): what it measures, the exact formula, what input it needs, how to read it, the suggested weight with the reason, and a suggested setting. Each dimension name and weight box has a tooltip; "Reset to suggested weights" puts the defaults back. The table results show the counts behind every number (for example "2 of 3 audited values match the reference") and say why a dimension was not assessed (and that it does not lower the score). Grade limits (85 / 70) and the weights are project defaults, stated as such.
- **Taskbar logo:** the Hub and Prediction Lab looked for the logo only in their own folder (the Hub has none) and could show the Python icon. The icon is now also searched in the sibling program folders, so every program shows the same logo in the window and the taskbar.
- **Author name:** the default developer name is "Mohammad T. Alipour" and the university is no longer shown (CITATION.cff and the built-in about defaults). An existing about.json of yours is never overwritten: edit its "developer" entry if it still shows the old text.
- Tests: 52 Data Quality tests (new: icon lookup in an installed layout, score text equal to the code, table counts) and 122 EEG Studio tests (new: categories). The Qt windows (Measures page buttons, score window, taskbar) were only syntax-checked here, not run on Windows.
- ICA and PCA are not included yet. ICA is a preprocessing step (before epoching) and needs MNE, which was not available to test here; see UPDATE_NOTES.

## 1.11.0 - Update 13 (Data Quality Checker: quality criteria based on the literature)
Cumulative: contains Updates 2-13. Only the Data Quality Checker changes; EEG Studio results are not affected.

- **Alpha reactivity (EC/EO) is no longer a quality criterion.** It is a physiological trait (and can be a study variable), so it no longer lowers the score, no longer makes a file "Needs review", and is shown as information only (`weak_alpha_reactivity(info)`; the ratio stays in its column).
- **Muscle / high-frequency noise** is now measured on data that is *not* low-passed at 45 Hz: per channel the 25-100 Hz power (mains and its harmonic excluded) divided by the 1-25 Hz power, compared across channels with a robust z (> 5, as in PREP). The old 30-45 Hz share is kept only as an information flag, because the 45 Hz filter hides most muscle activity. New columns: `hf_noise_channel_frac`, `hf_noise_z`.
- **Electrode bridging** now uses the electrical distance of Alschuler et al. (2014): variance of the difference of two channels in 1-s epochs (0.5-30 Hz), scaled by 100 / median, cutoff taken from a near-zero peak of the distribution (ED <= 5, cutoff at the next minimum <= 10), a pair is bridged when at least 50 % of its epochs are under it. The old |r| > 0.98 check stays as a second screen. New column: `bridge_ed_cutoff`.
- **Flat channels:** also flagged when a channel stays constant for more than 5 s (clean_rawdata default), not only by std or zero-difference share (`--flat-sec`).
- **Correlation:** added the PREP-style windowed check (98th percentile of |r| below 0.4 in more than 1 % of 1-s windows). If more than half of the channels fail it, the check is treated as uninformative (`channels_mutually_uncorrelated(info)`) and no channel is flagged by it.
- **Line noise:** channels whose line noise is a robust-z outlier (> 4, clean_rawdata uses 4 SD; with at least 3 dB) are marked. A file with more than 10 dB line noise now gets `line_noise_needs_notch(info)` instead of a warning, since a notch filter fixes it.
- **Epoch rejection:** the rate is also reported for 100, 150 and 200 uV (`<segment>_reject_frac_ptp100/150/200`) so you can report how sensitive results are to the fixed threshold, and the number of clean epochs (`<segment>_clean_epochs`).
- **Explicit exclusion rules:** new columns `exclude_recommended` and `exclude_reasons` list the rule-based reasons (truncated file, too little clean data, bad feature channels, rank-deficient covariance, many bad channels, duplicate ...). Use these, not the DQS number, for exclusion decisions; the DQS stays a heuristic for ranking files.
- **Honest labelling:** thresholds without a published source (clipping 0.5 %, line noise 10 dB, spectral slope -0.3, blink 100 uV / 30 %, 150 uV epoch limit, 90 s clean data, DQS weights and grade cuts) are project defaults, adjustable, and are not described as standards.
- Tests: 44 Data Quality tests (new: flat run, windowed correlation, electrical distance, high-frequency noise, alpha as information, sensitivity and exclusion columns), on synthetic data only. Not tested on real recordings; thresholds taken from PREP, clean_rawdata and Alschuler were checked against their papers but not tuned.

## 1.10.1 - Update 12 (fixes: CSD in connectivity, quality review; more tests)
Cumulative: contains Updates 2-12. Fixes only; no new features, no change to results made without CSD.

- **Current source density now reaches every connectivity measure.** With "Current source density" on, the single-channel measures, PLV, coherence and the other array-based measures already used the CSD data, but PLI, wPLI and imaginary coherence (computed by MNE-Connectivity) still used the original epochs, and the graph metrics are built from PLI by default - so a CSD run silently mixed two kinds of data. They now use the same CSD-transformed epochs. **Results made with CSD on by an earlier version are recomputed when you resume** (the CSD version is part of the settings fingerprint). Runs with CSD off are unchanged and are not recomputed.
- **Review recordings by quality (Dataset):** dropping a recording now unticks **every** file of that subject and label. Before, when two ticked files shared a subject and label (for example a raw and a preprocessed copy), only the audited one was unticked, the other was still analysed and could shrink the common channel set without notice. The list in the review also shows a subject/label as long as any of its files is ticked.
- **Tests:** the test folder now also holds the dataset-scan, channel-audit, runner and table tests (scan of flat, nested and BIDS folders, .set + .fdt pairs, common healthy channels, resume, parallel run, cancel), plus regression tests for both fixes above (the CSD test checks the exact array handed to MNE-Connectivity; the review test covers the unticking logic, which was moved into two small functions). The Dataset page itself was not run in a Qt window here.

## 1.10.0 - Update 11 (Signal Windowing, new input formats, Signal Viewer, text size)
Cumulative: contains Updates 2-11.

- **Signal Splitter is now Signal Windowing.** New mode "Fixed-length windows": equal windows over the whole file with an **overlap in percent** (0-95 %; 10 s windows at 50 % start every 5 s). Cuts still happen at data-record borders, so the real overlap is shown after rounding. Overlapping windows are drawn on separate rows of the timeline, so an overlap is visible. The Hub, menus and installer shortcut use the new name.
- **New input formats** for Quality checker, Signal Windowing and Signal Viewer: BrainVision (.vhdr, with .vmrk and .eeg), EEGLAB (.set, with .fdt) and GDF 1.x / 2.x, besides EDF and BDF. They are converted once to a BDF copy in a cache folder (24-bit, markers kept); your files are never changed. Choosing a .vmrk, .eeg or .fdt file opens its header file. Output of these formats is BDF. EEGLAB .set files saved as MATLAB v7.3 and epoched .set files give a clear message. The quality audit now also reads BDF directly.
- **Signal Viewer display filter** explained (hover the box) and corrected: it only changes the picture (zero-phase Butterworth, file untouched); a **custom band** (low / high Hz) and brain-wave presets (delta, theta, alpha, beta, gamma) were added; the spectrum is now computed from the **unfiltered** signal (it used to be filtered, which hid line noise); the start-up margin now grows for low edges (no swing at the left edge for 0.5 Hz); the delta label in the spectrum was fixed.
- **Viewer lag removed:** the signal is read and filtered in chunks and reused while scrolling, redraws are merged, and long traces are drawn with a min/max envelope that keeps spikes.
- **Text size** (View > Larger / Smaller / Default text size, Ctrl+= / Ctrl+- / Ctrl+0) in the Hub, Data Quality Checker and Prediction Lab; remembered.
- **Tooltips** on the options of the Quality checker, Signal Windowing, Viewer, table tools and the Hub; long card descriptions moved into hover text (look for the ⓘ).
- **Export:** Signal Viewer "Export view" (PNG 300 dpi, SVG, PDF, or the shown signals as CSV); head map "Export image".
- Tests: 38 Data Quality tests (new: formats, windowing, viewer filter and cache). The Qt windows were only syntax-checked here, and the GDF / BrainVision / EEGLAB readers were checked on files written from the published layouts, not on recordings from real devices.
- The installer shortcut is now called Signal Windowing; an older "Signal Splitter" shortcut can be deleted.

## 1.9.0 - Update 10 (channel review, preprocessing order, connectivity display, results, text size)
Cumulative: contains Updates 2-10.

- **Review recordings by quality (Dataset):** after "Check channels now", recordings are ranked from the most to the fewest healthy channels and grouped (Complete / Minor / Moderate / Severe loss). Tick or untick each recording, or untick every recording that loses more than N channels; only ticked recordings are processed and the common channel set is recomputed from them. Opens automatically when a recording loses more than five channels.
- **Preprocessing order corrected** to the standard: EEG pick, notch, band-pass, resample, interpolate bad channels, average reference. Filters now run before resampling (no aliasing; a valid notch frequency), interpolation before the reference.
  **Results made with 1.8.0 or earlier are recomputed when you resume** (the order is part of the settings fingerprint). Notch is skipped when the line frequency is not below half the sampling rate.
- **Only ticked features are written to the output** - verified for every single-channel measure by a test. FAA_* / ASY_* columns are derived from Alpha log power and exist only when it is ticked (now stated in its description).
- **Connectivity display and storage:** new connectivity_edges.csv (long format: subject, condition, method, source, target, value, directed) next to matrices.npz; Results has a Connectivity heat map and a group-mean matrix with channel labels, a colour bar, a masked diagonal, a fixed 0-1 scale (diverging for signed measures) and from-to axes for directed measures.
- **Results page:** display types grouped by purpose (Distribution, Comparison, Relationship, Connectivity); features grouped by category with a Category filter; a category filter for the table columns.
- **Export plot** (PNG 300 dpi, SVG, PDF, or the plotted values as CSV) for every plot in Results.
- **Text size:** View > Larger / Smaller / Default text size (Ctrl+= / Ctrl+- / Ctrl+0) for the whole Feature Extraction application; remembered.
- **Tooltips** on every option of the Dataset, Preprocessing, Measures, Run and Results pages; long descriptions moved from the page into hover text.
- **User guide is now English:** docs\EEG_Studio_Guide_en.docx (whole suite). The Hub opens it first.
- Tests: 113 unit tests pass (new: channel ranking, step order, selected-only output, connectivity storage and plots). The Qt windows (review dialog, pages, text size) were only syntax-checked here, not run; real MNE data was not used.
- Coming in Update 11 (Hub / Data Quality side): Signal Splitter renamed Signal Windowing with overlap in percent, Signal Viewer waveform and display-filter fixes, new input formats (.set, .fdt, .gdf, .bdf, .vhdr, .vmrk, .eeg), text size, tooltips and export there.

## 1.8.0 - Update 9 (spectral, connectivity, graph, complexity and spatial methods)
Cumulative: contains Updates 2-9.

All new computations are opt-in (off by default) and do not change existing outputs or the 'resume' check of finished runs.
- **Spectral (Feature Extraction > Measures):** multitaper band power, real specparam (periodic / aperiodic; needs the optional library), IAF-anchored bands (Klimesch), spectral flatness, Renyi / Tsallis entropy,
  wavelet (DWT db4) energies and wavelet entropy, empirical mode decomposition (EMD) features - wavelet and EMD are built in, so PyWavelets and EMD-signal are no longer optional libraries.
- **Complexity:** approximate, fuzzy and dispersion entropy; recurrence quantification (RQA); multifractal DFA; box-counting and Sevcik fractal dimension.
- **Connectivity:** partial directed coherence (PDC), directed transfer function (DTF), mutual information, symbolic transfer entropy, S-estimator, synchronization likelihood, phase-amplitude coupling (mean vector length, envelope PLV).
  MI, synchronization likelihood and PDC (symmetrised) can be the matrix for graph metrics; directed matrices are saved in matrices.npz.
- **Graph:** local efficiency, participation coefficient, rich club, hubs, algebraic connectivity; Network-Based Statistic for group comparison (extras_cli nbs).
- **Spatial / events / physiology:** current source density (spherical spline; checkbox in Dataset), hemispheric asymmetry for central / parietal / temporal / occipital pairs (added to the Alpha log power measure),
  Morlet ERSP and ITPC (extras_cli ersp), ECG heart-rate variability (extras_cli hrv).
- **System check** lists the new computations (ids S1-S6, N1-N5, X1-X5, X7) with the version that added them. **Validation script** checks the new single-channel measures against signals with known properties.
- **User guide** (Persian) extended with the new computations and their output columns.
- Not implemented: N6 (connectivity in source space; needs a head model and MNE) and X6 (ICA component features; depends on your own preprocessing).
- Tested on synthetic signals with known truth (50+ unit tests); not yet checked on real recordings or on a Windows machine with PySide6/MNE.

## 1.7.0 - Update 8 (more models, evaluation tools, optional libraries, guide)
Cumulative: contains Updates 2-8.

- **Loading screen** is now the same wave-art splash as Feature Extraction, shown for every program (same size and place, so the hand-over is seamless).
- **Prediction Lab - regression:** Ridge, Lasso, Elastic Net, SVR (linear/RBF), Kernel Ridge, Gaussian process (uncertainty per participant), Random forest, Extra trees, Gradient boosting, Bayesian Ridge, Sparse PLS.
- **Classification:** Logistic Elastic Net, Riemannian MDM, tangent space + SVM, CSP + LDA, Random forest, Gradient boosting; confusion matrix, calibration and Brier score.
- **Evaluation:** bootstrap confidence intervals, model comparison (Nadeau-Bengio corrected t-test, Wilcoxon), Holm and FDR correction, covariates and a covariates-only reference model, permutation importance on held-out folds, SHAP (optional), learning curve and power helpers,
  feature selection inside the CV (filter, RFE, stability selection, mRMR), full ComBat and Riemannian alignment (training data only), leave-one-site-out CV.
- **Optional libraries** (PyWavelets, EMD-signal, specparam, SHAP; PyWavelets and EMD-signal were dropped again in 1.8.0): tried automatically when updating and when the environment is built; Hub > Optional libraries and install_optional.bat install them with one click.
- **System check** (Hub) now lists the names of all computations with availability and the version that added them, and the optional libraries.
- **User guide** (Persian): Hub > User guide, docs\EEG_Studio_Guide_fa.docx.
- Works with new scikit-learn versions (LogisticRegression penalty argument); the model registry loads inside parallel workers. Persian texts added.

## 1.6.0 - Update 7 (Prediction Lab for general use)
Cumulative: contains Updates 2-7.

- **Prediction Lab window and Hub card.** A graphical page (Data / Analysis / Run, with Report, Plot and Log tabs) opens from the Hub or the new shortcut mode; it runs the same engine as the command line.
- **Classification.** Binary groups (e.g. patient/control, responder/non-responder): logistic L2/L1, LDA (shrinkage), SVM linear/RBF, Riemannian tangent space + logistic, with a prior baseline.
  Metrics: AUC, balanced accuracy, accuracy, F1, MCC, sensitivity, specificity. Stratified repeated nested CV and permutation test.
- **Plugin models.** Drop a .py file in PredictionLab\plugins (see example_plugin.py.txt) to add any scikit-learn-style model; a broken plugin is skipped and reported, it never stops a run.
- **Clear input checks.** Before any computation: missing/duplicate IDs, unmatched participants, constant or empty features, too few subjects, wrong target type - each with a plain message.
- **Stroop is optional.** The target can be any column; building the Stroop interference change from trial-level files is one option (--stroop).
- **Progress and Cancel** also work during the permutation test. Persian texts added for the new screens.

## 1.5.0 - Update 6 (one version number, loading window, channel head map)
Cumulative: contains Updates 2-6.

- **One version for the whole suite.** Hub, Data Quality Checker, Signal Splitter/Viewer, Feature Extraction, the reproducibility files and the installer all read the same number from
  `version.json`. Scheme: MAJOR.MINOR.PATCH - every update with new features raises MINOR (Update 2 = 1.1.0 ... Update 6 = 1.5.0), fixes only raise PATCH (1.5.1), an incompatible change raises MAJOR.
  `EEG_Studio_Validation\check_versions.py` confirms all places agree; `set_version.py 1.6.0` changes them together. Your personal fields in `about.json` are not touched by updates.
- **Loading window.** Starting any program from a shortcut now shows a small window with the logo, program name and version at once, and closes by itself as soon as the program window is open
  (at most 90 s). If it cannot run, the program starts without it.
- **Channels on the head.** In the file detail of the Data Quality Checker the channel map is now interactive and larger: every channel at its scalp position with its name, head with nose and ears,
  colour by status or by amplitude, correlation with neighbours, line noise, muscle activity or clipping (bad channels keep an X in every mode), numbers on hover, click to pin the details,
  feature channels with an orange ring, and a list of channels whose position is not known (e.g. ECG).

## 1.4.0 - Update 5 (remaining Feature Extraction additions)
Cumulative: contains Updates 2-5. Everything below is opt-in: default outputs of existing analyses are unchanged.

Feature Extraction
- **Single-channel measures:** sample entropy, permutation entropy, multiscale entropy (MSE_1..5, area), log10 band power, alpha log power (adds frontal alpha asymmetry
  FAA_F4_F3, FAA_F8_F7, ... to the subject summary when both channels of a pair are analysed).
- **Connectivity:** coherence, debiased wPLI (Vinck 2011), orthogonalised amplitude-envelope correlation (AEC, robust to volume conduction), theta-gamma phase-amplitude coupling (Tort MI).
  Coherence, debiased wPLI and AEC can also be chosen as the matrix for graph metrics.
- **Event-related and spatial (command line, `python -m eeg_studio.extras_cli`):** ERP peak amplitude/latency/mean (e.g. P300, N2), ERD/ERS band-power change, EEG microstates (4 classes: duration, occurrence, coverage, GEV, transitions).
- `tests/test_update5.py` and `EEG_Studio_Validation/validate_measures.py` (41 checks): every new measure is checked against signals with a known answer
  (white noise SampEn about 2.2, lagged vs zero-lag coupling, volume conduction removed by AEC, planted P300 latency, planted ERD of -75 %, four planted microstate maps recovered).

PredictionLab
- `pl_tools.py`: results folder -> features.csv for the models; tidy long format (CSV / Parquet if pyarrow is installed / MATLAB .mat); scalp map of one feature (no MNE needed).
- `pl_qc.py` (via `pl_tools.py qc`): which features are reliable (odd/even-epoch ICC with Spearman-Brown correction, missing share, constant columns, epochs per subject).
- `pl_harmonize.py`: location-scale batch/site harmonisation fitted on training participants only (not covariate-aware ComBat).

Limits: the new settings appear in the Feature Extraction window but the window and the full pipeline run could only be checked here without MNE and without a display; please run one subject and send a screenshot or the log if anything looks wrong.

## 1.3.0 - Update 4 (thesis support + Feature Extraction additions)
Cumulative: contains Updates 2, 3 and 4. Settings, about.json and the Python environments are never touched.

Feature Extraction (existing defaults unchanged)
- Graph: **threshold 0** = full weighted graph (no edge removed). New opt-in metrics: **Node strength** (Strength_Avg), **Small-worldness** (Small_World_Sigma,
  weight-shuffled surrogates) and **Minimum spanning tree** (MST_Mean_Strength, MST_Leaf_Fraction, MST_Diameter). They are off by default, so existing outputs keep their columns.
- New measure **Aperiodic 1/f slope** (Aperiodic_Exponent, Aperiodic_Offset, Aperiodic_R2): robust log-log fit of 2-40 Hz, peaks down-weighted (not the FOOOF algorithm). Off by default.
- `validate_measures.py`: 37 checks pass. The Katz-classic test now checks only Brownian < white noise (a pure sine is outside the classic formula's range) and the Lyapunov test uses
  a sine with 1 % noise (a noiseless sine has zero neighbour distance, so the estimate is undefined by design). No measure code was changed.

New folder PredictionLab (command line; needs no extra installation, uses the Feature Extraction environment)
- Repeated nested cross-validation at participant level for PCR, PLSR and Riemannian tangent space + Ridge; baseline Mean model; MAE, RMSE, out-of-sample R2 (Q2), Pearson r;
  permutation test (whole procedure repeated on shuffled targets); feature stability; test-retest ICC (`pl_icc.py`); Stroop target helpers (`pl_stroop.py`).
- `pl_data.py`: preprocessed EDF -> band covariance matrices (theta/alpha/beta, epochs, Riemannian mean), channel-label matching, subject-ID matching with the target table.
- Validated with simulated cohorts (planted signal recovered; pure noise gives no skill; selection-outside-CV leakage demonstrated). Try: `PredictionLab\run_prediction_lab.bat --demo`.

## 1.2.0 - Update 3 (Data Quality Checker)
New
- **Signal Viewer** tab: scroll through an EDF/BDF recording (read only), choose channels, display filters (never changes the file), notch, markers,
  channels flagged bad by the quality check in red, live spectrum (PSD). Select a part with the mouse and send it to the Splitter.
- **Why this score?** panel for every file: plain-language reasons and suggested actions (score stays labelled as a heuristic).
- **Dataset overview** after "List files": different sampling rates / channel names, truncated files, identical headers, fewer files than usual per subject.
- **Reproducibility**: every analysis folder now contains `reproducibility.json/.txt` (software, Python, OS, package versions, settings).
- **Splitter**: visual timeline (drag to add a range, markers shown), saved templates (EO/EC presets and your own).
- **Settings profiles** for the quality check (save / load / delete named thresholds and protocol).
- About > **Versions** tab. Hub: Signal Viewer card.
- `tests/`: validation of the quality engine with synthetic signals (sine, pink noise, flat / noisy channel, mains noise, duplicates) and a GUI smoke test.
- `EEG_Studio_Validation/validate_measures.py`: checks the Feature Extraction measures against signals with known properties (read only).

## 1.1.0 - Update 2
- Taskbar / window icon is the EEG Studio icon; Hub footer no longer cut off; `apply_update.bat` finds the installation by itself.

## 1.0.0 - first package
- Hub, Data Quality Checker (EEG and tables), optional Signal Splitter, Feature Extraction, Inno Setup installer, Persian (RTL) interface,
  update check, problem report, citation and terms.
