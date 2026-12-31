# Validation kit

Phase 2 of the software-paper plan: show that the numbers are right.

1. `tests/test_validation_known_answers.py` (runs in CI, numpy only): known-answer signals (white noise, Brownian motion,
   sine, shared-source and volume-conduction mixtures) and checks against naive reimplementations written from the published
   definitions (`reference_defs.py`).
2. `compare_external.py` (run on your own machine): compares with antropy, NeuroKit2, MNE-Connectivity on synthetic or
   real epochs. Install: `pip install antropy mne mne-connectivity neurokit2`.
3. `thresholds.json` was fixed before the first comparison run. Do not edit it after seeing results.

Reading a failure: first ask whether the two tools define the measure the same way (window, normalisation, tolerance).
A documented difference is a result, not a bug.

## First comparison run (12 Dec 2026, Python 3.15.2, synthetic epochs)
Entropy and fractal measures agreed with antropy 0.2.3 and NeuroKit2 0.3.0 to rounding error; debiased wPLI^2 agreed with
MNE-Connectivity 0.9.0 to rounding error. The one failure was coherence: EEG Studio reports magnitude-squared coherence,
MNE-Connectivity's `coh` is the non-squared magnitude |E[Sxy]|/sqrt(E[Sxx]E[Syy]) (its documentation). The failing row is kept in
the report on purpose; a second row compares with the matching definition.

## Real recordings (LEMON)
1. `py -m validation.make_epochs --data <LEMON folder> --out <epochs folder> --n-subjects 20 --condition EC`
   (EEG Studio's own loading and preprocessing; the first 20 subjects in sorted order; manifest.json records every choice).
2. `py -m validation.compare_external --epochs-dir <epochs folder> --out validation_results_lemon`

## Round 2 (13 Dec 2026): more single-channel measures
`tests/test_validation_round2.py` (CI): band powers, IAF, spectral edge, zero crossings, line length, energy, statistics,
TKEO, approximate entropy, Sevcik FD, DFA, Hurst and Lempel-Ziv against theory (white noise, sine, Brownian motion, uniform
distribution) and independent definitions. `compare_external.py` adds antropy (zero crossings, Lempel-Ziv, approximate
entropy, DFA) and NeuroKit2 (Sevcik, Hurst). Thresholds: `thresholds.json` version 2 (new values derived from theory
before the new tests were run). Not covered yet: correlation dimension, Lyapunov, RQA, MF-DFA, EMD, DWT, specparam,
and connectivity measures other than coherence and wPLI^2.

## Round 3: graph metrics
`tests/test_validation_graph.py` checks graph metrics against known-answer graphs and independent NumPy reference
implementations in `validation/reference_defs.py` (the references do not use NetworkX). Coverage includes average degree,
average clustering, path length, global efficiency and average betweenness; complete and star graph expectations;
thresholding at 0%, 50%, 80% and 90%; equivalent full-matrix, upper-triangle, flattened and lower-triangle input layouts;
NaN handling; and disconnected-graph path-length behavior. These tests complement the graph-metric implementation in
`eeg_studio/core/graph.py`.

The graph metrics are therefore covered by the current validation tests; they should not be listed as an outstanding
validation area.

## HRV from an ECG channel (issue #8, part 1)
`tests/test_validation_hrv.py` (CI, numpy and scipy only): a synthetic ECG repeats one fixed beat shape at sample-exact
times (`synthetic.ecg_known_beats`) at 250, 500 and 1000 Hz. R peaks must be within one sample of the true beats, every RR
interval must be recovered exactly, and HR, SDNN, RMSSD and pNN50 must equal the Task Force (1996) definitions in
`reference_defs.py`. `compare_hrv.py` (run on your own machine; `pip install neurokit2`) compares the R peaks and these four
values with NeuroKit2 on 24 synthetic ECGSYN recordings. Limits: `thresholds.json` version 3 (`hrv` block), committed before
the first run. Results and the differences found: `validation_results/REPORT_hrv.md`. EEG Studio divides NN50 by the number
of successive differences (N - 1); NeuroKit2 and the Task Force wording divide by the number of intervals (N). Not covered
yet: LF, HF and LF/HF, and real ECG.
