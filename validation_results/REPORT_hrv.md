# Validation: HRV from an ECG channel against NeuroKit2 (2026-12-31)

Issue #8, part 1. Synthetic ECG from NeuroKit2's ECGSYN model: 24 recordings of 300 s at 250 Hz (mean heart rate 55, 70, 85 and 100 bpm; heart-rate SD 2, 5 and 8 bpm; seeds 1 and 2; NeuroKit2's default noise). Tool: NeuroKit2 0.3.0 (NumPy 2.6.0, SciPy 1.18.1, Python 3.13, macOS). Numbers: results_hrv.csv (one row per comparison) and recordings_hrv.csv (one row per recording). Limits: validation/thresholds.json version 3; the 'hrv' block and the agreement class of every row were committed before the first run. Script: `python -m validation.compare_hrv` (about 17 minutes, mostly ECGSYN). Real ECG was not used in this round.

## Results

| Rows | Class | Result |
|---|---|---|
| HR, SDNN and RMSSD, same R peaks | exact | pass (largest relative difference 4.5e-14) |
| pNN50, same R peaks | exact | **fail, as written down before the run**: NeuroKit2 0.26-0.37% lower |
| [matched] pNN50, NeuroKit2 x N/(N-1) | exact | pass (1.8e-16) |
| HR, SDNN, RMSSD and pNN50, each tool's own R peaks | close | pass (Pearson r 0.9996 or higher; median relative difference 0.4% or less) |
| R peaks: sensitivity and positive predictive value | hrv | pass: 9,332 of NeuroKit2's 9,335 beats paired (0.99968); 1 extra beat (0.99989) |
| R peaks: median timing difference | hrv | pass: 0 ms in every recording |

## Differences to report

1. **pNN50 denominator.** EEG Studio divides NN50 by the number of successive differences (N - 1); NeuroKit2 divides by the number of RR intervals (N), as the Task Force (1996) text reads. The values differ by the factor N/(N-1), 0.2-0.4% for these 5-minute recordings. Documented, not changed.
2. **Three missed beats**, all at the same moment (t = 216 s) of the three seed-1 recordings with heart-rate SD 8 bpm: a smaller beat (R height 0.66-0.80 of the median) that came 0.47-0.54 s after the previous one. In the 85 bpm recording its integrated QRS energy was 0.99 of the fixed threshold (35% of the 99th percentile). The two intervals around it merge into one that is still inside the 0.3-2.0 s range, so it is kept: SDNN changed by -3.8, -2.8 and -0.6%, RMSSD by -0.7, +2.1 and +11.3% (55, 70 and 85 bpm). Pan and Tompkins (1985) search back with a lower threshold when an interval exceeds 166% of the recent average; `detect_r_peaks` has no search-back. This is the effect described in #8, on a realistic ECG, and is input for parts 2 (quality columns) and 3 (missed and ectopic beats).
3. **One extra beat** in the last 20 ms of one recording (299.98 s of 300 s): a beat cut off by the end of the recording, which EEG Studio keeps and NeuroKit2 does not.
4. **pNN50 is sensitive to small timing differences.** It counts successive differences above 50 ms, so a 1-sample (4 ms) timing difference can move one across the threshold. With every beat paired, pNN50 still differed by up to 9.3% (relative) in recordings with few such differences; SDNN and RMSSD by at most 0.7% and 0.8%. In the four recordings examined beat by beat, 91-97% of paired beats were on the same sample and the rest within 1 sample.

## Not covered

LF, HF and LF/HF; real ECG (MIT-BIH is planned in the Signal Processing team); noise and artefacts beyond NeuroKit2's default noise; sampling rates other than 250 Hz in this comparison (the known-answer tests cover 250, 500 and 1000 Hz).
