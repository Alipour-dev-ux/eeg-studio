# Validation report

Data: synthetic epochs; shape (40, 6, 1000); sfreq 250.0 Hz
Thresholds: validation/thresholds.json (version 1)

| measure | reference tool | version | rule | pearson | spearman | median rel diff | max rel diff | passed |
|---|---|---|---|---|---|---|---|---|
| perm_entropy(order=3) | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 1.111e-16 | 3.341e-16 | yes |
| sample_entropy(m=2,r=0.2) | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 0 | 0 | yes |
| higuchi_fd(kmax=10) | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 2.068e-11 | 2.068e-11 | yes |
| katz_fd | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 1.824e-16 | 5.131e-16 | yes |
| petrosian_fd | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 0 | 0 | yes |
| hjorth_mobility(per sample) | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 0 | 0 | yes |
| hjorth_complexity | antropy | 0.2.3 | close | 1.0000 | 1.0000 | 0 | 0 | yes |
| spectral_entropy(fft) | antropy | 0.2.3 | ranking | 1.0000 | 1.0000 | 0 | 0.0003215 | yes |
| perm_entropy(order=3) | neurokit2 | 0.3.0 | ranking | 1.0000 | 1.0000 | 1.11e-16 | 3.341e-16 | yes |
| higuchi_fd(kmax=10) | neurokit2 | 0.3.0 | close | 1.0000 | 1.0000 | 5.825e-16 | 1.733e-15 | yes |
| magnitude-squared coherence 8-13 Hz (EEG Studio) vs MNE 'coh' (not squared): definitions differ | mne-connectivity | 0.9.0 | close | 0.9561 | 0.9571 | 0.8136 | 0.8587 | NO |
| coherence magnitude 8-13 Hz (same definition as MNE 'coh') | mne-connectivity | 0.9.0 | close | 1.0000 | 1.0000 | 0 | 3.174e-16 | yes |
| wPLI^2 debiased 8-13 Hz | mne-connectivity | 0.9.0 | ranking | 1.0000 | 1.0000 | 2.013e-16 | 3.382e-15 | yes |

A failure is not automatically a bug: explain it (definition, windowing, estimator) before judging.