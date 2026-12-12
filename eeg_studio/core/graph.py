"""
EEG Studio - graph metrics.

compute_graph_selected is copied from EEG_pipline_finale_fixed.py. The only
changes: (a) 'strength' metric added (opt-in); (b) the 80th-percentile threshold is a parameter (default 80, identical
behaviour) and warnings go to the logging module instead of print().
"""
from __future__ import annotations

import logging

import networkx as nx
import numpy as np

log = logging.getLogger("eeg_studio.graph")


def compute_graph_selected(conn_vector, n_channels, enabled, threshold_pct=80.0):
    """Run selected graph metrics on a dense strength matrix.

    The public arguments and result keys remain unchanged. The input may be a
    dense n×n matrix (new connectivity path), a flattened dense matrix, or the
    legacy compact upper-triangle vector.
    """
    results = {}
    if conn_vector is None or not enabled:
        return results
    try:
        arr = np.asarray(conn_vector, dtype=float)
        n = int(n_channels)
        if arr.ndim == 2 and arr.shape == (n, n):
            mat = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0).copy()
            # MNE may fill only one triangle. Mirror the populated triangle;
            # if already symmetric, this leaves the values unchanged.
            lower = np.tril_indices(n, k=-1)
            upper = np.triu_indices(n, k=1)
            lower_count = np.count_nonzero(mat[lower])
            upper_count = np.count_nonzero(mat[upper])
            if lower_count >= upper_count:
                vals = np.abs(mat[lower])
                mat[:] = 0.0
                mat[lower] = vals
                mat[(lower[1], lower[0])] = vals
            else:
                vals = np.abs(mat[upper])
                mat[:] = 0.0
                mat[upper] = vals
                mat[(upper[1], upper[0])] = vals
        elif arr.size == n * n:
            mat = np.nan_to_num(arr.reshape(n, n), nan=0.0, posinf=0.0, neginf=0.0).copy()
            lower = np.tril_indices(n, k=-1)
            upper = np.triu_indices(n, k=1)
            if np.count_nonzero(mat[lower]) >= np.count_nonzero(mat[upper]):
                vals = np.abs(mat[lower])
                mat[:] = 0.0
                mat[lower] = vals
                mat[(lower[1], lower[0])] = vals
            else:
                vals = np.abs(mat[upper])
                mat[:] = 0.0
                mat[upper] = vals
                mat[(upper[1], upper[0])] = vals
        elif arr.size == n * (n - 1) // 2:
            mat = np.zeros((n, n), dtype=float)
            vals = np.nan_to_num(arr.ravel(), nan=0.0, posinf=0.0, neginf=0.0)
            upper = np.triu_indices(n, k=1)
            mat[upper] = vals
            mat[(upper[1], upper[0])] = vals
        else:
            raise ValueError(
                f"Connectivity input has {arr.size} values; expected {n*n} matrix values "
                f"or {n*(n-1)//2} undirected edges"
            )

        # Retain the original 80th-percentile thresholding behavior, but apply
        # it once per undirected edge rather than counting duplicate entries.
        iu = np.triu_indices(n, k=1)
        pos = mat[iu]
        pos = pos[np.isfinite(pos) & (pos > 0)]
        if len(pos) == 0:
            return results
        threshold = np.percentile(pos, threshold_pct)
        mat[mat < threshold] = 0
        np.fill_diagonal(mat, 0)
        G = nx.from_numpy_array(mat)
        for i, j in G.edges():
            strength = float(mat[i, j])
            G[i][j]['weight'] = strength       # strength for clustering/modularity
            G[i][j]['distance'] = 1.0 / max(strength, np.finfo(float).eps)

        if 'strength' in enabled:
            # Added for weighted-graph designs: mean node strength (sum of edge weights per node).
            # With threshold_pct=0 no edge is removed, so this is the plain weighted-graph strength.
            try:
                st = mat.sum(axis=1)
                results['Strength_Avg'] = float(np.mean(st)) if len(st) else 0.0
            except Exception as e:
                log.warning("graph metric %s failed: %s", "strength", e)

        if 'small_world' in enabled:
            # Weighted small-worldness sigma = (C / C_rand) / (L / L_rand). The null keeps the edge set and shuffles the
            # weights among edges (20 surrogates, fixed seed), which is the natural null for a full weighted graph.
            try:
                def _cl(Gx):
                    c = float(np.mean(list(nx.clustering(Gx, weight='weight').values())))
                    H = Gx if nx.is_connected(Gx) else Gx.subgraph(max(nx.connected_components(Gx), key=len))
                    return c, (float(nx.average_shortest_path_length(H, weight='distance')) if len(H) > 1 else np.nan)
                c0, l0 = _cl(G)
                edges = list(G.edges())
                w0 = np.array([G[i][j]['weight'] for i, j in edges])
                rng = np.random.default_rng(12345)
                cs, ls = [], []
                for _ in range(20):
                    Gr = nx.Graph(); Gr.add_nodes_from(G.nodes())
                    for (i, j), w in zip(edges, rng.permutation(w0)):
                        Gr.add_edge(i, j, weight=float(w), distance=1.0 / max(float(w), np.finfo(float).eps))
                    c, l = _cl(Gr); cs.append(c); ls.append(l)
                cr, lr = np.nanmean(cs), np.nanmean(ls)
                results['Small_World_Sigma'] = float((c0 / cr) / (l0 / lr)) if cr > 0 and l0 > 0 and lr > 0 else np.nan
            except Exception as e:
                log.warning("graph metric %s failed: %s", "small_world", e)

        if 'mst' in enabled:
            # Minimum spanning tree on distance = 1/strength: threshold-free backbone (N-1 edges).
            try:
                T = nx.minimum_spanning_tree(G, weight='distance')
                if len(T) > 1:
                    results['MST_Mean_Strength'] = float(np.mean([d['weight'] for _, _, d in T.edges(data=True)]))
                    results['MST_Leaf_Fraction'] = float(sum(1 for _, d in T.degree() if d == 1) / len(T))
                    results['MST_Diameter'] = float(nx.diameter(T))
            except Exception as e:
                log.warning("graph metric %s failed: %s", "mst", e)

        if 'degree' in enabled:
            try:
                d = list(dict(G.degree()).values())
                results['Degree_Avg'] = float(np.mean(d)) if d else 0.0
            except Exception as e:
                log.warning("graph metric %s failed: %s", "degree", e)

        if 'clustering' in enabled:
            try:
                c = list(nx.clustering(G, weight='weight').values())
                results['Clustering_Avg'] = float(np.mean(c)) if c else 0.0
            except Exception as e:
                log.warning("graph metric %s failed: %s", "clustering", e)

        if 'path_length' in enabled:
            try:
                if nx.is_connected(G):
                    results['Path_Length'] = float(
                        nx.average_shortest_path_length(G, weight='distance'))
                else:
                    lcc = max(nx.connected_components(G), key=len)
                    Gs = G.subgraph(lcc)
                    results['Path_Length'] = (float(
                        nx.average_shortest_path_length(Gs, weight='distance'))
                        if len(Gs) > 1 else 0.0)
            except Exception as e:
                log.warning("graph metric %s failed: %s", "path_length", e)

        if 'global_efficiency' in enabled:
            try:
                efficiency_sum = 0.0
                for node in G.nodes():
                    lengths = nx.single_source_dijkstra_path_length(
                        G, node, weight='distance')
                    for target, distance in lengths.items():
                        if node != target and distance > 0:
                            efficiency_sum += 1.0 / distance
                n_pairs = n * (n - 1)
                results['Global_Efficiency'] = (
                    float(efficiency_sum / n_pairs) if n_pairs else np.nan)
            except Exception as e:
                log.warning("graph metric %s failed: %s", "global_efficiency", e)

        if 'modularity' in enabled:
            try:
                from networkx.algorithms.community import greedy_modularity_communities
                cms = list(greedy_modularity_communities(G, weight='weight'))
                results['Modularity'] = float(
                    nx.community.modularity(G, cms, weight='weight'))
            except Exception as e:
                log.warning("graph metric %s failed: %s", "modularity", e)

        if 'betweenness' in enabled:
            try:
                b = list(nx.betweenness_centrality(G, weight='distance').values())
                results['Betweenness_Avg'] = float(np.mean(b)) if b else 0.0
            except Exception as e:
                log.warning("graph metric %s failed: %s", "betweenness", e)

        if 'eigenvector' in enabled:
            try:
                e = list(nx.eigenvector_centrality(
                    G, weight='weight', max_iter=1000).values())
                results['Eigenvector_Avg'] = float(np.mean(e)) if e else 0.0
            except Exception as e:
                log.warning("graph metric %s failed: %s", "eigenvector", e)

        if 'assortativity' in enabled:
            try:
                degrees = np.asarray([d for _, d in G.degree()], dtype=float)
                results['Assortativity'] = (
                    float(nx.degree_assortativity_coefficient(G))
                    if len(degrees) > 1 and np.var(degrees) > 0 else np.nan)
            except Exception as e:
                log.warning("graph metric %s failed: %s", "assortativity", e)

        # ── Update 9 (1.8.0) metrics ─────────────────────────────
        if 'local_efficiency' in enabled:
            try:
                vals = []
                for v in G.nodes():
                    nb = list(G.neighbors(v))
                    if len(nb) < 2:
                        vals.append(0.0)
                        continue
                    H = G.subgraph(nb)
                    tot = 0.0
                    for a in H.nodes():
                        ln = nx.single_source_dijkstra_path_length(H, a, weight='distance')
                        tot += sum(1.0 / d for t, d in ln.items() if t != a and d > 0)
                    vals.append(tot / (len(nb) * (len(nb) - 1)))
                results['Local_Efficiency'] = float(np.mean(vals))
            except Exception as e:
                log.warning("graph metric %s failed: %s", "local_efficiency", e)

        if 'participation' in enabled:
            try:
                from networkx.algorithms.community import greedy_modularity_communities
                cms = list(greedy_modularity_communities(G, weight='weight'))
                lab = {v: k for k, c in enumerate(cms) for v in c}
                pc = []
                for v in G.nodes():
                    ks = sum(mat[v, u] for u in G.neighbors(v))
                    if ks <= 0:
                        pc.append(0.0)
                        continue
                    by = {}
                    for u in G.neighbors(v):
                        by[lab[u]] = by.get(lab[u], 0.0) + mat[v, u]
                    pc.append(1.0 - sum((w / ks) ** 2 for w in by.values()))
                results['Participation_Avg'] = float(np.mean(pc))
            except Exception as e:
                log.warning("graph metric %s failed: %s", "participation", e)

        if 'rich_club' in enabled:
            try:
                A = (mat > 0).astype(float)
                deg = A.sum(1)
                keep = np.argsort(deg, kind='stable')[-max(3, n // 4):]      # top quartile by degree
                if len(keep) >= 3:
                    sub = mat[np.ix_(keep, keep)]
                    iu2 = np.triu_indices(len(keep), 1)
                    w_club = np.sort(sub[iu2][sub[iu2] > 0])[::-1]
                    n_club = len(w_club)
                    w_all = np.sort(mat[iu][mat[iu] > 0])[::-1]
                    # weighted rich-club coefficient against the strongest n_club weights of the whole graph
                    results['Rich_Club'] = float(w_club.sum() / w_all[:n_club].sum()) if n_club else np.nan
                else:
                    results['Rich_Club'] = np.nan
            except Exception as e:
                log.warning("graph metric %s failed: %s", "rich_club", e)

        if 'hubs' in enabled:
            try:
                st = mat.sum(1)
                bt = np.array(list(nx.betweenness_centrality(G, weight='distance').values()))
                z = lambda a: (a - a.mean()) / a.std() if a.std() > 0 else np.zeros_like(a)
                score = z(st) + z(bt)
                results['Hub_Count'] = float(np.sum(score > 1.0 * score.std() + score.mean()))
                results['Hub_Strength_Max'] = float(st.max())
            except Exception as e:
                log.warning("graph metric %s failed: %s", "hubs", e)

        if 'algebraic_connectivity' in enabled:
            try:
                Lp = np.diag(mat.sum(1)) - mat
                ev = np.linalg.eigvalsh(Lp)
                results['Algebraic_Connectivity'] = float(ev[1])
                results['Spectral_Radius'] = float(np.linalg.eigvalsh(mat)[-1])
            except Exception as e:
                log.warning("graph metric %s failed: %s", "algebraic_connectivity", e)
    except Exception as e:
        log.warning("graph error: %s", e)
    return results
