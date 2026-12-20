"""How answers are scored and how numbers are summarised."""
import numpy as np


class Truth:
    """Exact answers, found by comparing a query with every document its role may read."""

    def __init__(self, vectors, queries, roles, allowed, k):
        self.vectors, self.queries, self.roles, self.allowed, self.k = vectors, queries, roles, allowed, k
        self.limit, self.size = np.zeros(len(queries)), np.zeros(len(queries), int)
        for start in range(0, len(queries), 64):
            scores = queries[start:start + 64] @ vectors.T
            for i, row in enumerate(scores, start):
                mine = row[allowed[roles[i]]]
                self.size[i] = min(k, len(mine))
                if self.size[i]:
                    self.limit[i] = np.partition(mine, len(mine) - self.size[i])[len(mine) - self.size[i]]

    def recall(self, i, found):
        """Share of the exact top k that was returned. A document with the same similarity as the
        k-th exact answer also counts, because AG News contains identical articles."""
        if not self.size[i]:
            return 1.0
        good = [d for d in set(found) if self.allowed[self.roles[i], d]]
        hits = int((self.vectors[good] @ self.queries[i] >= self.limit[i] - 1e-5).sum()) if good else 0
        return min(hits, self.size[i]) / self.size[i]

    def forbidden(self, i, found):
        """Documents returned that the role may not read."""
        return sum(not self.allowed[self.roles[i], d] for d in set(found))


def summary(ms):
    ms = np.asarray(ms)
    return {"mean": float(ms.mean()), "p50": float(np.percentile(ms, 50)),
            "p95": float(np.percentile(ms, 95)), "p99": float(np.percentile(ms, 99)), "n": len(ms)}


def zipf(n, theta, rng):
    """Zipf weights over n items in random order (theta 0 means equal weights)."""
    w = 1 / np.arange(1, n + 1) ** theta
    return rng.permutation(w / w.sum())
