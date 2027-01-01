# EEG Studio: methods and stated limitations (1.17.1)

Written from the code. The full table (definition, formula, parameters, shortest epoch, reference, limitation) is `EEG_Studio_measures_reference.csv`.

## Preprocessing

Defaults, in order: pick EEG channels (always); interpolate bad channels, resample (250 Hz), notch, band-pass (1-40 Hz), average reference (each 'auto'); ASR and ICA off; CSD off; 2 s epochs. run_report.json lists the steps applied to each run.

## Single-channel measures: limitations to report

- **hurst_exponent**: dispersional analysis over halving bin sizes; only a few scales on short epochs, so treat it as a rough estimate.
- **hjorth_parameters**: Mobility is in rad/s (divide by 2*pi for Hz); depends on the band left after filtering.
- **frequency_domain_features**: Welch, Hann, segment of up to 4 s (the whole epoch when it is shorter); Gamma = 30-45 Hz; relative power refers to 0-45 Hz.
- **spectral_entropy**: periodogram of the whole epoch, Shannon entropy normalised to 0-1.
- **rqa**: m = 3; delay = first autocorrelation value below 1/e (at most 50); recurrence rate 10%; diagonal lines of 2 or more; no Theiler window (only the main diagonal is excluded); only the first 600 samples of an epoch; DET, L, ENTR, LAM.
- **emd_features**: sifting with cubic-spline envelopes, at most 12 sifts per IMF (stop when the normalised change < 0.03), at most 5 IMFs; relative energy of IMF1-3, IMF1 frequency and IMF count.
- **correlation_dimension**: unreliable on short noisy epochs; do not read it as a dimension of the brain.
- **morphological_length**: identical to Line_Length (same formula): use only one of the two.
- **line_length**: identical to Morphological_Length (same formula): use only one of the two.

## Connectivity

| Column | As implemented | Limitation | Reference |
|---|---|---|---|
| `PLI` | Phase Lag Index via MNE-Connectivity (multitaper, band average) | insensitive to zero-lag coupling, and therefore also misses real zero-lag coupling | Stam et al. 2007, Hum. Brain Mapp. 28:1178 |
| `wPLI` | Weighted PLI via MNE-Connectivity (multitaper, band average); not debiased (see wPLI_debiased) | positively biased with few epochs | Vinck et al. 2011, NeuroImage 55:1548 |
| `Imaginary_Coherence` | Imaginary part of coherency via MNE-Connectivity; the whole-head value is the SIGNED mean over pairs | positive and negative pairs cancel: use Imaginary_Coherence_abs to compare strength | Nolte et al. 2004, Clin. Neurophysiol. 115:2292 |
| `PLV_pn_eeg` | Phase-locking value: zero-phase FIR band-pass and Hilbert phase; within-epoch or across-epochs definition | affected by volume conduction | Lachaux et al. 1999, Hum. Brain Mapp. 8:194 |
| `Coherence` | Magnitude-SQUARED coherence, abs(Sxy)^2 / (Sxx Syy), Hann window, spectra averaged over epochs, then mean over band bins | affected by volume conduction; biased upwards with few epochs; MNE 'coh' is the non-squared value | Nunez et al. 1997, Electroencephalogr. Clin. Neurophysiol. 103:499 |
| `wPLI_debiased` | Debiased squared wPLI, Hann window, mean over band bins | needs at least 3 epochs; can be slightly negative (clipped in saved matrices) | Vinck et al. 2011, NeuroImage 55:1548 |
| `AEC_orth` | Amplitude-envelope correlation after pairwise orthogonalisation (Butterworth order 4, zero phase; 10% trimmed at each epoch edge; mean of both directions; mean over epochs) | envelope correlation on short epochs is noisy | Hipp et al. 2012, Nat. Neurosci. 15:884 |
| `MI` | Mutual information (nats) of band-filtered signals, equal-count bins, Miller-Madow correction | uses at most 20 epochs spread over the recording | Miller 1955 |
| `Sync_Likelihood` | Simplified synchronisation likelihood (embedding dimension 5, reference rate 0.05) | uses at most 8 epochs; simplified form | Stam & van Dijk 2002, Physica D 163:236 |
| `S_Estimator` | S-estimator from the eigenvalues of the band-filtered correlation matrix, mean over epochs | one value per recording; depends on the number of channels | Carmeli et al. 2005, NeuroImage 25:339 |
| `PDC` | Partial directed coherence from a least-squares MVAR model (order by BIC on the first epoch, at most 8) | uses at most 20 epochs; assumes stationarity; many channels need long epochs | Baccala & Sameshima 2001, Biol. Cybern. 84:463 |
| `DTF` | Directed transfer function from the same MVAR model | uses at most 20 epochs | Kaminski & Blinowska 1991, Biol. Cybern. 65:203 |
| `STE` | Symbolic transfer entropy (order 3, delay 1, step 1), nats; column name STE | uses at most 20 epochs; not the continuous-valued transfer entropy | Staniek & Lehnertz 2008, Phys. Rev. Lett. 100:158101 |
| `PAC_MI` | Tort modulation index, theta phase (4-8 Hz) and gamma amplitude (30-45 Hz), 18 bins, mean over channels | needs a sampling rate above 90 Hz; muscle activity can raise it | Tort et al. 2010, J. Neurophysiol. 104:1195 |
| `PAC_MVL` | Normalised mean vector length, theta-gamma | as PAC_MI | Ozkurt & Schnitzler 2011, J. Neurosci. Methods 201:438 |
| `PAC_PLV` | Phase locking between theta phase and the theta-filtered phase of the gamma envelope | as PAC_MI | Cohen 2008, J. Neurosci. Methods 168:494 |

Optional columns (off by default): `<method>_frontal`, `_fronto_parietal`, `_interhemispheric`, `_max`. `Imaginary_Coherence_abs` is always written with `Imaginary_Coherence`.

## Graph measures

Graph measures use one connectivity matrix (auto = PLI if enabled), absolute weights, keeping edges at or above the chosen percentile (default 80, i.e. the strongest 20%); path distance = 1 / weight. The threshold fixes the number of edges, so Degree_Avg is nearly determined by the channel count.

## Validation status

- Single-channel measures have been compared with reference tools (scripts in `validation/` of the repository).
- Coherence (squared), debiased wPLI and orthogonalised AEC give the same values as MNE-Connectivity on synthetic data with matched band and window (`tests/test_update22_crosscheck.py`).
- PLI, wPLI and imaginary coherence are calls to MNE-Connectivity. PLV is a different estimator from MNE `plv`, and the other connectivity measures have known-answer tests only.
- Measures added in 1.8.0, compared with NeuroKit2, PyWavelets, PyEMD, MNE and SciPy on synthetic data (`validation/compare_external_round3.py`): same values for RQA determinism, Sevcik dimension, spectral flatness and Tsallis entropy; same values after matching the definition for Renyi and dispersion entropy (log base), fuzzy entropy (membership power), multitaper power (taper weights) and wavelet energies (start sample). Differences to report: fuzzy entropy uses power n = 2 (NeuroKit2 default n = 1); MF-DFA uses segments from both ends; wavelet level energies depend on where the transform starts; EMD results depend strongly on the sifting rules (rank correlation 0.66 with PyEMD). Box-counting dimension, IAF-anchored bands and the RQA indices L, ENTR and LAM were not compared.

## Shortest epoch

The table column `min_samples_250Hz` is the shortest epoch at which a measure returns a value. It does not mean the value is stable. `iaf_bands` needs 512 samples, more than the default 2 s at 250 Hz (500 samples).

## Heart-rate variability (command `extras_cli hrv`)
R peaks are found with a Pan-Tompkins-style detector. An RR interval is left out when it is outside 0.3-2.0 s or differs by more than 20 % from the median of up to 5 intervals on each side. RMSSD and pNN50 use successive differences between two usable neighbours only. HRV_quality is "ok" up to 5 % left out, "check" up to 20 %, and "unreliable" above that (all values NaN). These limits are project choices, not a published classifier. Rhythms with strong true irregularity, such as atrial fibrillation or frequent ectopy, will be marked unreliable; this tool is not for clinical rhythm analysis. It was tested on synthetic ECG only.
