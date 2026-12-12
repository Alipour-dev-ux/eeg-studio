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
