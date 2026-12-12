"""EEG Studio - Network-Based Statistic: family-wise-error-controlled comparison of connectivity matrices between two groups (Update 9)."""
from __future__ import annotations

import numpy as np


def nbs(A, B, threshold=3.0, n_perm=1000, seed=0):
    """Zalesky et al. 2010. A (nA, n, n) and B (nB, n, n): subject connectivity matrices of two groups.
    Edges with |t| above `threshold` (pooled-variance t) form connected components; each component's size (edge count) is tested
    against the permutation distribution of the LARGEST component, which controls family-wise error. Returns a dict with
    'components' (list of {nodes, n_edges, p}), 'tmap' and the null maxima."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import connected_components
    A, B = np.asarray(A, float), np.asarray(B, float)
    n = A.shape[1]
    iu = np.triu_indices(n, 1)
    XA, XB = A[:, iu[0], iu[1]], B[:, iu[0], iu[1]]
    allx = np.vstack([XA, XB])
    na, nb = len(XA), len(XB)

    def tstat(x, lab):
        a, b = x[lab], x[~lab]
        va, vb = a.var(0, ddof=1), b.var(0, ddof=1)
        sp = np.sqrt(((len(a) - 1) * va + (len(b) - 1) * vb) / (len(a) + len(b) - 2)) + 1e-30
        return (a.mean(0) - b.mean(0)) / (sp * np.sqrt(1.0 / len(a) + 1.0 / len(b)))

    def comps(t):
        m = np.abs(t) > threshold
        adj = np.zeros((n, n), bool)
        adj[iu[0][m], iu[1][m]] = True
        adj = adj | adj.T
        k, lab = connected_components(csr_matrix(adj), directed=False)
        out = []
        for c in range(k):
            nodes = np.where(lab == c)[0]
            if len(nodes) < 2:
                continue
            ne = int(adj[np.ix_(nodes, nodes)].sum() // 2)
            if ne:
                out.append({"nodes": nodes.tolist(), "n_edges": ne})
        return out

    lab0 = np.r_[np.ones(na, bool), np.zeros(nb, bool)]
    t0 = tstat(allx, lab0)
    obs = comps(t0)
    rng = np.random.default_rng(seed)
    null = np.zeros(n_perm)
    for p in range(n_perm):
        lab = rng.permutation(lab0)
        c = comps(tstat(allx, lab))
        null[p] = max((x["n_edges"] for x in c), default=0)
    for c in obs:
        c["p"] = float((np.sum(null >= c["n_edges"]) + 1) / (n_perm + 1))
    tm = np.zeros((n, n))
    tm[iu] = t0
    return {"components": sorted(obs, key=lambda c: -c["n_edges"]), "tmap": tm + tm.T, "null_max": null}
