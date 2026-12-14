"""Measure registry (names, groups, descriptions, output columns).

Kept free of numpy/scipy imports so the GUI can start without loading the numerical stack.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class MeasureSpec:
    key: str
    label: str
    group: str
    description: str
    outputs: tuple
    default: bool = False
    slow: bool = False


G_FRACTAL = "Fractal dimension"
G_NONLIN = "Nonlinear / chaos"
G_ENTROPY = "Entropy / complexity"
G_TIME = "Time domain"
G_FREQ = "Frequency domain"
SINGLE_GROUPS = [G_FRACTAL, G_NONLIN, G_ENTROPY, G_TIME, G_FREQ]

_BANDS = ("Delta", "Theta", "Alpha", "Beta", "Gamma")

SINGLE_CHANNEL_SPECS: List[MeasureSpec] = [
    MeasureSpec("petrosian_fd", "Petrosian FD", G_FRACTAL,
                "Fractal dimension from sign changes of the signal derivative. Fast.",
                ("Petrosian_FD",), True),
    MeasureSpec("katz_fd_matlab", "Katz FD (MATLAB version)", G_FRACTAL,
                "Katz fractal dimension, 2-D Euclidean form from Katz_FD.m. Input is scaled to µV.",
                ("Katz_FD",), True),
    MeasureSpec("katz_fd", "Katz FD (classic)", G_FRACTAL,
                "Classic 1-D distance version of Katz FD.",
                ("Katz_FD_classic",), False),
    MeasureSpec("higuchi_fd", "Higuchi FD (kmax=10)", G_FRACTAL,
                "Higuchi fractal dimension, matches fractal.py. Slope of log curve length vs log 1/k.",
                ("Higuchi_FD",), True),
    MeasureSpec("higuchi_fd_v2", "Higuchi FD v2 (kmax=8)", G_FRACTAL,
                "MATLAB-style Higuchi variant. Usually redundant with Higuchi v1.",
                ("Higuchi_FD_v2",), False),
    MeasureSpec("correlation_dimension", "Correlation dimension", G_FRACTAL,
                "Grassberger-Procaccia dimension with automatic delay (autocorrelation) and embedding (FNN). Slowest measure.",
                ("Correlation_Dimension",), True, True),
    MeasureSpec("dfa_original", "DFA", G_NONLIN,
                "Detrended fluctuation analysis (log-spaced windows). Long-range temporal correlations.",
                ("DFA",), True),
    MeasureSpec("dfa_alternative", "DFA (alternative)", G_NONLIN,
                "DFA with np.logspace window sizes.",
                ("DFA_alt",), False),
    MeasureSpec("hurst_exponent", "Hurst exponent", G_NONLIN,
                "Dispersional analysis estimate of the Hurst exponent.",
                ("Hurst_Exponent",), True),
    MeasureSpec("lyaprosen", "Largest Lyapunov (Rosenstein)", G_NONLIN,
                "Rosenstein largest Lyapunov exponent with FNN embedding and Theiler window. Unit: 1/s. Slow.",
                ("Largest_Lyapunov",), True, True),
    MeasureSpec("lyapunov_simple", "Largest Lyapunov (fixed embedding)", G_NONLIN,
                "Rosenstein with fixed embedding m=5, tau=1. Unit: 1/s.",
                ("Largest_Lyapunov_simple",), False),
    MeasureSpec("spectral_entropy", "Spectral entropy", G_ENTROPY,
                "Normalised Shannon entropy of the power spectrum.",
                ("Spectral_Entropy",), True),
    MeasureSpec("lempel_ziv_complexity", "Lempel-Ziv complexity", G_ENTROPY,
                "Binary (median-threshold) Lempel-Ziv complexity.",
                ("Lempel_Ziv_Complexity",), True),
    MeasureSpec("statistical_features", "Statistical features", G_TIME,
                "Mean, variance, RMS, peak-to-peak, skewness, kurtosis. Amplitudes are in volts (MNE units).",
                ("Mean", "Variance", "RMS", "Peak_to_peak", "Skewness", "Kurtosis"), True),
    MeasureSpec("hjorth_parameters", "Hjorth parameters", G_TIME,
                "Activity, mobility (rad/s: 2*pi*f for a sine of f Hz) and complexity.",
                ("Hjorth_Activity", "Hjorth_Mobility", "Hjorth_Complexity"), True),
    MeasureSpec("zero_crossing_rate", "Zero-crossing rate", G_TIME,
                "Fraction of samples where the sign changes.",
                ("Zero_Crossing_Rate",), True),
    MeasureSpec("morphological_length", "Morphological length", G_TIME,
                "Sum of absolute first differences.",
                ("Morphological_Length",), True),
    MeasureSpec("line_length", "Line length", G_TIME,
                "Sum of absolute first differences (seizure-detection feature).",
                ("Line_Length",), True),
    MeasureSpec("signal_energy", "Signal energy", G_TIME,
                "Sum of squares of the signal.",
                ("Signal_Energy",), True),
    MeasureSpec("tkeo", "Teager-Kaiser energy (TKEO)", G_TIME,
                "Mean and max of the Teager-Kaiser energy operator.",
                ("TKEo_Mean", "TKEo_Max"), True),
    MeasureSpec("frequency_domain_features", "Band powers + ratios", G_FREQ,
                "Absolute/relative power in Delta, Theta, Alpha, Beta, Gamma plus Theta/Beta, Alpha/Theta, Beta/Alpha.",
                tuple([f"Abs_{b}" for b in _BANDS] + [f"Rel_{b}" for b in _BANDS]
                      + ["Theta_Beta_Ratio", "Alpha_Theta_Ratio", "Beta_Alpha_Ratio"]), True),
    MeasureSpec("individual_alpha_frequency", "Individual alpha frequency", G_FREQ,
                "Alpha peak frequency and centre of gravity within 7-14 Hz.",
                ("IAF_Peak", "IAF_CoG"), True),
    MeasureSpec("spectral_edge_frequency", "Spectral edge frequency", G_FREQ,
                "SEF90 and SEF95.",
                ("SEF90", "SEF95"), True),
    MeasureSpec("aperiodic_1f", "Aperiodic 1/f slope", G_FREQ,
                "Robust log-log fit of the 2-40 Hz spectrum: exponent, offset and fit R2 (peaks down-weighted; not the FOOOF algorithm).",
                ("Aperiodic_Exponent", "Aperiodic_Offset", "Aperiodic_R2"), False),
    MeasureSpec("log_band_power", "Log10 band power", G_FREQ,
                "log10 of the absolute band powers (Delta..Gamma): closer to normal distribution, better for regression.",
                tuple(f"Log_Abs_{b}" for b in _BANDS), False),
    MeasureSpec("alpha_log_power", "Alpha log power (for FAA)", G_FREQ,
                "ln of absolute alpha power per channel. With F3/F4 (and F7/F8 ...) present the subject summary also gets "
                "frontal alpha asymmetry FAA_* = ln(right) - ln(left) and the ASY_* left-right pairs. These derived columns exist only when this "
                "measure is ticked.",
                ("Alpha_Log_Power",), False),
    MeasureSpec("sample_entropy", "Sample entropy", G_ENTROPY,
                "SampEn (m=2, r=0.2 SD, Chebyshev). Higher = less regular. Moderately slow.",
                ("Sample_Entropy",), False, True),
    MeasureSpec("permutation_entropy", "Permutation entropy", G_ENTROPY,
                "Bandt-Pompe permutation entropy (order 3, delay 1), normalised 0-1. Fast and robust to noise.",
                ("Permutation_Entropy",), False),
    MeasureSpec("multiscale_entropy", "Multiscale entropy (1-5)", G_ENTROPY,
                "Sample entropy of coarse-grained signal at scales 1-5 and its area (MSE_1..MSE_5, MSE_Area). Slow.",
                ("MSE_1", "MSE_2", "MSE_3", "MSE_4", "MSE_5", "MSE_Area"), False, True),
]

# ── Update 9 (1.8.0): additional single-channel measures (all opt-in; implementations in measures_spectral.py, measures_entropy.py, measures_dynamics.py) ──
_IAF_OUT = tuple(["IAF_Used", "IAF_Found"] + [f"IAF_{p}_{b}" for b in ("Theta", "Alpha1", "Alpha2", "Alpha3") for p in ("Abs", "Rel")])
SINGLE_CHANNEL_SPECS += [
    MeasureSpec("multitaper_power", "Multitaper band power", G_FREQ,
                "Band powers from a multitaper spectrum (DPSS, NW=3): lower variance than Welch on short epochs.",
                tuple([f"MT_Abs_{b}" for b in _BANDS] + [f"MT_Rel_{b}" for b in _BANDS]), False),
    MeasureSpec("specparam", "Periodic / aperiodic (specparam)", G_FREQ,
                "Real specparam (FOOOF) fit of 2-40 Hz: exponent, offset, R2, number of peaks, alpha peak frequency and power. "
                "Needs the optional library 'specparam' (Hub > Optional libraries).",
                ("SP_Exponent", "SP_Offset", "SP_R2", "SP_N_Peaks", "SP_Alpha_CF", "SP_Alpha_PW"), False, True),
    MeasureSpec("iaf_bands", "IAF-anchored bands (Klimesch)", G_FREQ,
                "Individual alpha frequency (multitaper peak, 7-14 Hz) and theta / alpha1-3 powers placed relative to it. "
                "Falls back to 10 Hz when no clear peak exists (IAF_Found = 0).",
                _IAF_OUT, False),
    MeasureSpec("spectral_flatness", "Spectral flatness", G_FREQ,
                "Geometric / arithmetic mean of the 1-45 Hz spectrum (1 = white, 0 = tonal).",
                ("Spectral_Flatness",), False),
    MeasureSpec("renyi_tsallis", "Renyi and Tsallis entropy", G_ENTROPY,
                "Generalised spectral entropies (alpha = 2).",
                ("Renyi_Entropy", "Tsallis_Entropy"), False),
    MeasureSpec("approximate_entropy", "Approximate entropy", G_ENTROPY,
                "ApEn (m=2, r=0.2 SD). Biased but classical. At most 1500 samples are used.",
                ("Approximate_Entropy",), False, True),
    MeasureSpec("fuzzy_entropy", "Fuzzy entropy", G_ENTROPY,
                "FuzzyEn (m=2, r=0.2 SD, exponential membership): smoother and more stable than SampEn.",
                ("Fuzzy_Entropy",), False, True),
    MeasureSpec("dispersion_entropy", "Dispersion entropy", G_ENTROPY,
                "Rostaghi and Azami dispersion entropy (m=2, 6 classes), normalised 0-1. Fast.",
                ("Dispersion_Entropy",), False),
    MeasureSpec("rqa", "Recurrence quantification (RQA)", G_NONLIN,
                "Determinism, mean diagonal line length, line entropy and laminarity at a fixed 10% recurrence rate.",
                ("RQA_DET", "RQA_L", "RQA_ENTR", "RQA_LAM"), False, True),
    MeasureSpec("mfdfa", "Multifractal DFA (MF-DFA)", G_NONLIN,
                "Generalised Hurst exponent h(2) and singularity width h(-3) - h(3).",
                ("MFDFA_h2", "MFDFA_width", "MFDFA_hmin", "MFDFA_hmax"), False, True),
    MeasureSpec("boxcount_fd", "Box-counting FD", G_FRACTAL,
                "Box-counting dimension of the waveform graph (box sizes 8-128).",
                ("BoxCount_FD",), False),
    MeasureSpec("sevcik_fd", "Sevcik FD", G_FRACTAL,
                "Sevcik fractal dimension (normalised waveform length).",
                ("Sevcik_FD",), False),
    MeasureSpec("dwt_features", "Wavelet (DWT, db4) energies", G_FREQ,
                "Relative energy in 5 detail levels + approximation and wavelet entropy. Built in (no extra library).",
                tuple([f"DWT_Rel_D{i}" for i in range(1, 6)] + ["DWT_Rel_A5", "DWT_Entropy"]), False),
    MeasureSpec("emd_features", "EMD (intrinsic mode functions)", G_FREQ,
                "Relative energy of the first 3 IMFs, dominant frequency of IMF1 and number of IMFs. Built in.",
                ("EMD_Rel_E1", "EMD_Rel_E2", "EMD_Rel_E3", "EMD_F1", "EMD_N_IMF"), False, True),
]

SINGLE_CHANNEL_BY_KEY: Dict[str, MeasureSpec] = {m.key: m for m in SINGLE_CHANNEL_SPECS}
DEFAULT_SINGLE_CHANNEL = [m.key for m in SINGLE_CHANNEL_SPECS if m.default]
