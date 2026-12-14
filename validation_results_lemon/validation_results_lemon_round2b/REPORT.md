# Validation report

Data: real epochs from C:\Users\PallaDium\Desktop\EEG-softwares\Article_workflow\lemon_epoch; shape (600, 10, 500); sfreq 250.0 Hz
Thresholds: validation/thresholds.json (version 2)

| measure | reference tool | version | rule | pearson | spearman | median rel diff | max rel diff | passed |
|---|---|---|---|---|---|---|---|---|
| perm_entropy(order=3) | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 1.408e-16 | 4.355e-16 | yes |
| sample_entropy(m=2,r=0.2) | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 0 | 0 | yes |
| higuchi_fd(kmax=10) | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 2.068e-11 | 2.068e-11 | yes |
| katz_fd | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 1.837e-16 | 3.968e-16 | yes |
| petrosian_fd | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 0 | 0 | yes |
| hjorth_mobility(per sample) | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 0 | 0 | yes |
| hjorth_complexity | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 0 | 0 | yes |
| spectral_entropy(fft) | antropy | 0.2.3 | ranking | 1.0000 | 1.0000 | 0 | 0.000723 | yes |
| zero_crossing_rate (EEG Studio divides by N, antropy by N-1) | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 0 | 0 | yes |
| lempel_ziv_complexity (median split, normalised) | antropy | 0.2.3 | close | 0.9994 | 0.9993 | 0 | 0.05263 | yes |
| approximate_entropy(m=2,r=0.2) | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 0 | 0 | yes |
| DFA (scale ranges differ) | antropy | 0.2.3 | ranking | 0.9910 | 0.9767 | 0.01306 | 0.06023 | yes |
| perm_entropy(order=3) | neurokit2 | 0.3.0 | ranking | 1.0000 | 1.0000 | 0 | 3.354e-16 | yes |
| higuchi_fd(kmax=10) | neurokit2 | 0.3.0 | close | 1.0000 | 1.0000 | 6.846e-16 | 2.403e-15 | yes |
| sevcik_fd | neurokit2 | 0.3.0 | close | 1.0000 | 1.0000 | 0 | 1.603e-16 | yes |
| hurst_exponent (dispersional vs NeuroKit2 estimator) | neurokit2 | 0.3.0 | ranking | 0.4449 | 0.4644 | 0.1415 | 0.5141 | NO |
| magnitude-squared coherence 8-13 Hz (EEG Studio) vs MNE 'coh' (not squared): definitions differ | mne-connectivity | 0.9.0 | close | 0.9879 | 0.9974 | 0.3183 | 0.749 | NO |
| coherence magnitude 8-13 Hz (same definition as MNE 'coh') | mne-connectivity | 0.9.0 | close | 1.0000 | 1.0000 | 0 | 2.121e-16 | yes |
| wPLI^2 debiased 8-13 Hz | mne-connectivity | 0.9.0 | ranking | 1.0000 | 1.0000 | 1.915e-16 | 7.799e-16 | yes |

## Hurst exponent on series with known H (fractional Gaussian noise, n=500, 40 series each)

| true H | EEG Studio mean (sd) | NeuroKit2 mean (sd) |
|---|---|---|
| 0.3 | 0.275 (0.054) | 0.376 (0.042) |
| 0.5 | 0.464 (0.060) | 0.525 (0.055) |
| 0.7 | 0.646 (0.065) | 0.652 (0.042) |
| 0.9 | 0.784 (0.069) | 0.767 (0.049) |

A failure is not automatically a bug: explain it (definition, windowing, estimator) before judging.