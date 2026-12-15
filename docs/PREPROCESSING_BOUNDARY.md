# What EEG Studio does and does not do to your data

EEG Studio Feature Extraction is a feature-extraction tool, not a full preprocessing suite.

## Done inside the program (optional, in this order)
1. Pick EEG channels  2. Notch filter (skipped if the line frequency is not below half the sampling rate)  3. Band-pass filter  4. Resample  5. Interpolate bad channels  6. Average reference  7. ASR burst repair (off by default)  8. ICA eye-artefact removal (off by default)  9. Epoching, with optional peak-to-peak epoch rejection.
Changing the order or the settings changes the results, so the settings are part of the resume fingerprint (turning ASR or ICA on makes Resume recompute).

### What the ICA step does and does not do
- FastICA with a fixed seed; the number of components explains 99 % of the variance.
- A component is removed only if it is frontal (weights on Fp1, Fp2, AF7, AF8, F7 ... at least 2.5 times the average) and spiky (excess kurtosis at least 5), at most 2 per recording. These are project thresholds, adjustable, not a published classifier.
- Heartbeat and muscle components are not recognised, and ICLabel is not used.
- It needs a high-pass of at least 1 Hz, at least 8 channels including frontal ones, and enough samples; otherwise the recording is left unchanged and the log says why. The log names every removed component with its scores.
- Check a few recordings before and after, and report the thresholds in your methods.

### What the ASR step does and does not do
- Our own implementation after Mullen et al. (2015) and the clean_rawdata defaults, not the MATLAB code: it is similar in spirit, not identical (no state carried across windows, a simpler fit of the reference distribution).
- Windows whose channel RMS values are not outliers form a clean reference (at least 30 s). For every principal axis the limit is the typical window RMS plus `cutoff` robust standard deviations (default 20; smaller = stronger). Windows of 0.5 s with 50 % overlap are rebuilt without the axes above the limit; at most 66 % of the axes are touched; clean windows are unchanged.
- It repairs short high-amplitude bursts (movement, electrode pops). It does not fix slow drifts, a continuously bad channel or heartbeat.
- It needs a high-pass of at least 0.5 Hz, interpolated bad channels, and at least 8 channels; otherwise the recording is left unchanged and the log says why. Check the log line of every recording.
- It was tested on synthetic data with known bursts; it was not compared with the MATLAB implementation. Report the cutoff in your methods.

## Not done (do it before, in EEGLAB / MNE-Python / your own pipeline)
- Removal of heartbeat or muscle artifacts, ICLabel-style component classification (ASR repairs bursts only, see above)
- Automatic bad-channel detection (use the Data Quality Checker or PREP / clean_rawdata and give the result as the channel list)
- Source localisation, re-referencing schemes other than average reference

## Rule of thumb
Give EEG Studio data that is already cleaned of muscle and heart artifacts (blinks can be handled by the optional ICA step, short bursts by the optional ASR step). State in your methods which tool did that and with which settings.
