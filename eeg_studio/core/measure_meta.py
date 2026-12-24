"""Documentation metadata of the measures (1.15.0): units, default parameters and literature references.

Metadata only: nothing here is used by a computation. The registry in measure_specs.py stays the single list of measures
and output columns; this module adds what a reader of a result table needs (data_dictionary.csv, docs reference table).
Entries that are not known are written as "not specified", never guessed.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from .measure_specs import SINGLE_CHANNEL_SPECS

NONE = "dimensionless"
# unit of a column: exact name first, then prefix; the default is dimensionless.
_UNIT_EXACT: Dict[str, str] = {
    "Mean": "V", "Variance": "V^2", "RMS": "V", "Peak_to_peak": "V", "Hjorth_Activity": "V^2",
    "Hjorth_Mobility": "rad/s", "Morphological_Length": "V", "Line_Length": "V", "Signal_Energy": "V^2",
    "TKEo_Mean": "V^2", "TKEo_Max": "V^2", "IAF_Peak": "Hz", "IAF_CoG": "Hz", "SEF90": "Hz", "SEF95": "Hz",
    "Aperiodic_Offset": "log10(V^2/Hz)", "SP_Offset": "log10(V^2/Hz)", "SP_Alpha_CF": "Hz", "SP_Alpha_PW": "log10(V^2/Hz)",
    "Alpha_Log_Power": "ln(V^2)", "Largest_Lyapunov": "1/s", "Largest_Lyapunov_simple": "1/s", "IAF_Used": "Hz",
    "EMD_F1": "Hz", "SP_N_Peaks": "count", "EMD_N_IMF": "count", "IAF_Found": "0/1 flag", "MVAR_Order": "samples (model order)",
    "MI": "nat", "STE": "nat", "subject": "identifier", "condition": "identifier", "channel": "identifier",
    "epoch": "index (0-based)", "unit": "identifier",
}
_UNIT_PREFIX: Tuple[Tuple[str, str], ...] = (
    ("Log_Abs_", "log10(V^2)"), ("Abs_", "V^2"), ("MT_Abs_", "V^2"), ("IAF_Abs_", "V^2"),
    ("FAA_", "ln(V^2) difference"), ("ASY_", "ln(V^2) difference"),
)


def unit_of(column: str) -> str:
    if column in _UNIT_EXACT:
        return _UNIT_EXACT[column]
    for p, u in _UNIT_PREFIX:
        if column.startswith(p):
            return u
    return NONE


# key -> (default parameters, reference). Parameters are read from the code and the registry descriptions.
META: Dict[str, Tuple[str, str]] = {
    "petrosian_fd": ("none", "Petrosian 1995, Proc. IEEE CBMS"),
    "katz_fd_matlab": ("none; input scaled to uV (Katz_FD.m form)", "Katz 1988, Comput. Biol. Med. 18:145"),
    "katz_fd": ("none; 1-D distances", "Katz 1988, Comput. Biol. Med. 18:145"),
    "higuchi_fd": ("kmax = 10", "Higuchi 1988, Physica D 31:277"),
    "higuchi_fd_v2": ("kmax = 8", "Higuchi 1988, Physica D 31:277"),
    "correlation_dimension": ("delay from autocorrelation; embedding from false nearest neighbours", "Grassberger & Procaccia 1983, Physica D 9:189"),
    "dfa_original": ("log-spaced window sizes", "Peng et al. 1994, Phys. Rev. E 49:1685"),
    "dfa_alternative": ("np.logspace window sizes", "Peng et al. 1994, Phys. Rev. E 49:1685"),
    "hurst_exponent": ("dispersional analysis", "Bassingthwaighte & Raymond 1994, Ann. Biomed. Eng. 22:432"),
    "lyaprosen": ("embedding by false nearest neighbours; Theiler window", "Rosenstein et al. 1993, Physica D 65:117"),
    "lyapunov_simple": ("m = 5, tau = 1", "Rosenstein et al. 1993, Physica D 65:117"),
    "spectral_entropy": ("normalised Shannon entropy of the power spectrum", "Shannon 1948, Bell Syst. Tech. J. 27:379"),
    "lempel_ziv_complexity": ("binarised at the median", "Lempel & Ziv 1976, IEEE Trans. Inf. Theory 22:75"),
    "statistical_features": ("none", "standard statistics"),
    "hjorth_parameters": ("none", "Hjorth 1970, Electroencephalogr. Clin. Neurophysiol. 29:306"),
    "zero_crossing_rate": ("none", "standard signal feature"),
    "morphological_length": ("none", "sum of absolute first differences"),
    "line_length": ("none", "Esteller et al. 2001, IEEE EMBS"),
    "signal_energy": ("none", "standard signal feature"),
    "tkeo": ("none", "Kaiser 1990, IEEE ICASSP"),
    "frequency_domain_features": ("Welch, Hann window, segment 4 s; bands Delta 0.5-4, Theta 4-8, Alpha 8-13, Beta 13-30, Gamma 30-45 Hz",
                                  "Welch 1967, IEEE Trans. Audio Electroacoust. 15:70"),
    "individual_alpha_frequency": ("search range 7-14 Hz", "Klimesch 1999, Brain Res. Rev. 29:169"),
    "spectral_edge_frequency": ("90% and 95% of spectral power", "standard spectral feature"),
    "aperiodic_1f": ("robust log-log fit, 2-40 Hz", "Donoghue et al. 2020, Nat. Neurosci. 23:1655 (idea; not the FOOOF algorithm)"),
    "log_band_power": ("log10 of the absolute band powers", "standard transform"),
    "alpha_log_power": ("natural log of absolute alpha power", "Allen et al. 2004, Biol. Psychol. 67:183 (asymmetry use)"),
    "sample_entropy": ("m = 2, r = 0.2 SD, Chebyshev distance", "Richman & Moorman 2000, Am. J. Physiol. 278:H2039"),
    "permutation_entropy": ("order 3, delay 1, normalised 0-1", "Bandt & Pompe 2002, Phys. Rev. Lett. 88:174102"),
    "multiscale_entropy": ("scales 1-5, coarse-grained sample entropy; MSE_Area = area over the scales", "Costa et al. 2002, Phys. Rev. Lett. 89:068102"),
    "multitaper_power": ("DPSS tapers, NW = 3; same five bands", "Thomson 1982, Proc. IEEE 70:1055"),
    "specparam": ("2-40 Hz fit; needs the optional library specparam", "Donoghue et al. 2020, Nat. Neurosci. 23:1655"),
    "iaf_bands": ("multitaper peak 7-14 Hz; falls back to 10 Hz when no peak", "Klimesch 1999, Brain Res. Rev. 29:169"),
    "spectral_flatness": ("1-45 Hz spectrum", "Johnston 1988, IEEE JSAC 6:314"),
    "renyi_tsallis": ("order alpha = 2", "Renyi 1961; Tsallis 1988, J. Stat. Phys. 52:479"),
    "approximate_entropy": ("m = 2, r = 0.2 SD, at most 1500 samples", "Pincus 1991, PNAS 88:2297"),
    "fuzzy_entropy": ("m = 2, r = 0.2 SD, exponential membership", "Chen et al. 2007, Med. Eng. Phys. 29:1146"),
    "dispersion_entropy": ("m = 2, 6 classes, normalised 0-1", "Rostaghi & Azami 2016, IEEE Signal Process. Lett. 23:610"),
    "rqa": ("fixed 10% recurrence rate", "Marwan et al. 2007, Phys. Rep. 438:237"),
    "mfdfa": ("q = -3,-2,-1,1,2,3; 14 scales, minimum scale 16; order-1 detrending", "Kantelhardt et al. 2002, Physica A 316:87"),
    "boxcount_fd": ("box sizes 8-128", "box-counting dimension of the waveform graph"),
    "sevcik_fd": ("none", "Sevcik 1998, Fractals 6"),
    "dwt_features": ("Daubechies-4, 5 levels, built in", "Mallat 1989, IEEE PAMI 11:674"),
    "emd_features": ("first 3 IMFs; built in", "Huang et al. 1998, Proc. R. Soc. A 454:903"),
}

# Per-measure external cross-check status is not recorded in the code base: the Phase 2 comparison was run by the author
# (see the validation report). Only the limitations that are stated explicitly are written here.
CROSS_CHECK: Dict[str, str] = {
    "hurst_exponent": "documented limitation (alternative method planned)",
    "correlation_dimension": "documented limitation (alternative method planned)",
}
CROSS_CHECK_DEFAULT = "see validation report (per-measure result not recorded here)"

SLOW_NOTE = {True: "slow", False: ""}


def reference_rows() -> List[dict]:
    rows = []
    for s in SINGLE_CHANNEL_SPECS:
        params, ref = META.get(s.key, ("not specified", "not specified"))
        rows.append({"measure": s.label, "key": s.key, "group": s.group, "definition": s.description,
                     "output_columns": " ".join(s.outputs), "default_parameters": params, "reference": ref,
                     "on_by_default": "yes" if s.default else "no", "speed": SLOW_NOTE[bool(s.slow)] or "normal",
                     "external_cross_check": CROSS_CHECK.get(s.key, CROSS_CHECK_DEFAULT)})
    return rows


def dictionary_rows(columns: List[str] = None) -> List[dict]:
    """One row per output column: column, measure, unit, parameter. `columns` limits the list (e.g. to what a run wrote)."""
    from .feature_catalog import category_of
    by_col: Dict[str, Tuple[str, str]] = {}
    for s in SINGLE_CHANNEL_SPECS:
        for c in s.outputs:
            by_col[c] = (s.label, META.get(s.key, ("not specified", ""))[0])
    cols = list(columns) if columns is not None else list(by_col)
    out = []
    for c in cols:
        if c in by_col:
            measure, param = by_col[c]
        else:
            measure, param = category_of(c), ("band conn_fmin-conn_fmax set in the run configuration"
                                              if category_of(c).startswith("Connectivity") else "see run_report.json config")
        out.append({"column": c, "measure": measure, "unit": unit_of(c), "parameter": param})
    return out
