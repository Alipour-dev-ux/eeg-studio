"""Eye-artefact removal with ICA (Update 15). Needs numpy and scikit-learn only; no MNE objects, so it can be tested alone.

What it does (all steps are logged, nothing is hidden):
  1. ICA (FastICA, fixed random seed) on the whole recording, number of components = enough to explain `variance` of the data
     (PCA step inside, so the rank lost by interpolation or the average reference is handled).
  2. A component is called an EYE component only when BOTH hold (project rules, not a published classifier):
       - its scalp weights are concentrated at the front: mean |weight| on frontal channels >= `frontal_ratio` x mean |weight| overall;
       - its time course is spiky: excess kurtosis >= `kurtosis`.
     At most `max_remove` components are removed (strongest frontal ratio first).
  3. The recording is rebuilt without them.
Not done: heartbeat, muscle and line-noise components are NOT detected (no ICLabel). Check the log line of every recording; for a thesis,
report the rule and the thresholds, and look at a few recordings before and after (in any EEG viewer).
Needs: data high-passed at 1 Hz or more (slow drifts make FastICA unstable), at least ~20 x k^2 samples for k components (Onton et al.).
"""
from __future__ import annotations

import logging
from typing import Dict, List, Sequence, Tuple

import numpy as np

log = logging.getLogger("eeg_studio.ica")

ICA_VERSION = 1
FRONTAL = ("FP1", "FP2", "FPZ", "AF7", "AF8", "AF3", "AF4", "AFZ", "F7", "F8")
DEFAULTS = {"variance": 0.99, "frontal_ratio": 2.5, "kurtosis": 5.0, "max_remove": 2, "seed": 97, "max_iter": 500}


def _frontal_idx(names: Sequence[str]) -> List[int]:
    out = []
    for i, n in enumerate(names):
        base = str(n).upper().replace("EEG", "").strip(" -_.")
        for suf in ("-REF", "-LE", "-A1", "-A2", "-M1", "-M2"):
            base = base.replace(suf, "")
        if base in FRONTAL:
            out.append(i)
    return out


def remove_eye_components(X: np.ndarray, ch_names: Sequence[str], variance: float = DEFAULTS["variance"],
                          frontal_ratio: float = DEFAULTS["frontal_ratio"], kurtosis: float = DEFAULTS["kurtosis"],
                          max_remove: int = DEFAULTS["max_remove"], seed: int = DEFAULTS["seed"],
                          max_iter: int = DEFAULTS["max_iter"]) -> Tuple[np.ndarray, Dict]:
    """X: (n_channels, n_samples). Returns (cleaned X, report). If anything prevents a reliable fit the data is returned unchanged
    and report['skipped'] says why."""
    from scipy.stats import kurtosis as _kurt
    from sklearn.decomposition import FastICA, PCA

    X = np.asarray(X, dtype=float)
    n_ch, n_t = X.shape
    rep: Dict = {"version": ICA_VERSION, "n_components": 0, "removed": [], "scores": [], "skipped": ""}
    front = _frontal_idx(ch_names)
    if not front:
        rep["skipped"] = "no frontal channel (Fp1, Fp2, AF7, AF8, ...) to recognise eye activity"
        return X, rep
    if n_ch < 8:
        rep["skipped"] = f"only {n_ch} channels (at least 8 are needed)"
        return X, rep
    if not np.all(np.isfinite(X)):
        rep["skipped"] = "the data contain non-finite values"
        return X, rep
    mean = X.mean(axis=1, keepdims=True)
    Xc = (X - mean).T                                              # samples x channels
    pca = PCA(n_components=float(variance), svd_solver="full").fit(Xc)
    k = int(pca.n_components_)
    rep["n_components"] = k
    if k < 3:
        rep["skipped"] = f"only {k} components explain {variance:.0%} of the variance"
        return X, rep
    if n_t < 20 * k * k:
        rep["skipped"] = f"recording too short for {k} components ({n_t} samples, at least {20 * k * k} needed)"
        return X, rep
    import warnings
    converged = False
    for attempt, (tol, sd) in enumerate(((1e-4, int(seed)), (1e-3, int(seed) + 1))):     # one retry with a looser limit
        ica = FastICA(n_components=k, whiten="unit-variance", random_state=sd, max_iter=int(max_iter), tol=tol)
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            S = ica.fit_transform(Xc)                              # samples x k
        if not any("converge" in str(x.message).lower() for x in w):
            converged = True
            break
    if not converged:
        rep["skipped"] = "ICA did not converge (data left unchanged)"
        return X, rep
    A = ica.mixing_                                                # channels x k
    absA = np.abs(A)
    overall = absA.mean(axis=0)
    ratio = absA[front].mean(axis=0) / np.maximum(overall, 1e-30)
    kur = _kurt(S, axis=0, fisher=True)
    rep["scores"] = [{"component": int(i), "frontal_ratio": round(float(ratio[i]), 2), "kurtosis": round(float(kur[i]), 2)}
                     for i in range(k)]
    cand = [i for i in np.argsort(-ratio) if ratio[i] >= frontal_ratio and kur[i] >= kurtosis][:int(max_remove)]
    rep["removed"] = [int(i) for i in cand]
    if not cand:
        return X, rep
    S2 = S.copy()
    S2[:, cand] = 0.0
    Xr = ica.inverse_transform(S2).T + mean
    return Xr, rep
