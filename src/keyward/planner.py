"""KeyWard's planner: which Redis keys exist and which documents each one holds.

Purity rule: a key belongs to a set of roles S, and a document may be stored under it only if
every role in S may read the document. The Redis login of a role opens only keys whose set S
contains that role, so a search can never return a document the role may not read.

Every role always has a key of its own (S = {role}). The planner adds shared keys on top.
"""
import heapq
import math
import time
from dataclasses import dataclass

from .rbac import bits


def greedy_cover(mask, shared):
    """Choose keys that together serve exactly the roles in `mask` (greedy set cover).

    `shared` holds the role sets that own a shared key. Only sets inside `mask` may be used
    (purity). Take the one that serves the most roles not served yet; roles left over, or
    served one at a time, use their own key."""
    usable = [s for s in shared if s & ~mask == 0]
    left, chosen = mask, []
    while usable:
        best = max(usable, key=lambda s: ((s & left).bit_count(), s.bit_count(), s))
        if (best & left).bit_count() < 2:
            break
        chosen.append(best)
        left &= ~best
        usable = [s for s in usable if s & left]
    return tuple(chosen) + tuple(1 << r for r in bits(left))


@dataclass
class Plan:
    shared: list          # role sets that own a shared key
    use_cover: bool
    copies: float         # copies stored per document
    reached: bool         # whether the storage budget was reached
    seconds: float

    def place(self, mask):
        """The role sets of the keys that must hold a document with this role set."""
        if self.use_cover:
            return greedy_cover(mask, self.shared)
        return (mask,) if mask in self._set() else tuple(1 << r for r in bits(mask))

    def _set(self):
        return set(self.shared)


def writes_per_change(mask, sets):
    """Expected Redis writes for one permission change of a document stored under the keys `sets`.

    When a role gets the document, it is added to that role's own key: 1 write. When one of the roles loses
    it, every key that serves this role must drop it, and the other roles of that key get it back in their
    own keys: |s| writes for a key that serves the roles s. Half of the changes are of each kind."""
    return 0.5 + 0.5 * sum(s.bit_count() ** 2 for s in sets) / mask.bit_count()


def plan_keys(class_sizes, budget, cost, query_weight, change_weight=None, changes_per_query=0.0,
              use_cover=True, max_candidates=300):
    """Start with one key per role, then add shared keys until storage is within the budget.

    class_sizes    role set -> number of documents with exactly that role set
    budget         largest number of stored copies per document
    cost           (a, b, w): searching a key with n documents takes a + b*log2(n) ms, and one
                   write takes w ms (measured on the same machine)
    query_weight   share of searches made by each role
    change_weight  role set -> share of permission changes that hit it

    Each step adds the shared key that saves the most copies per millisecond it costs. The cost is the added
    search time, plus the added time of permission changes: a shared key makes a change more expensive."""
    start = time.perf_counter()
    a, b, w = cost
    change_weight = change_weight or {}
    n_docs = sum(class_sizes.values())
    limit = budget * n_docs
    candidates = sorted((m for m in class_sizes if m.bit_count() > 1),
                        key=lambda m: (-class_sizes[m] * (m.bit_count() - 1), m))[:max_candidates]
    if use_cover:
        above = {c: [m for m in class_sizes if c & ~m == 0] for c in candidates}
    else:
        above = {c: [c] for c in candidates}
    usable = {m: [] for m in class_sizes}                    # shared keys a class could use
    n_keys = {m: m.bit_count() for m in class_sizes}         # keys that hold the class now
    writes = {m: 1.0 for m in class_sizes}                   # writes per permission change now
    copies = sum(class_sizes[m] * n_keys[m] for m in class_sizes)

    def effect(c):
        saved, stored, more_writes, after = 0, 0, 0.0, {}
        for m in above[c]:
            if use_cover:
                chosen = greedy_cover(m, usable[m] + [c])
                used = c in chosen
            else:
                chosen, used = (m,), True
            new = len(chosen)
            after[m] = new, writes_per_change(m, chosen)
            if used:
                stored += class_sizes[m]
            saved += class_sizes[m] * (n_keys[m] - new)
            more_writes += change_weight.get(m, 0.0) * (after[m][1] - writes[m])
        if saved <= 0:
            return 0.0, 0, after
        added = sum(query_weight[r] for r in bits(c)) * (a + b * math.log2(1 + stored))
        return saved / max(added + changes_per_query * w * more_writes, 1e-12), saved, after

    heap = [(-effect(c)[0], i, c) for i, c in enumerate(candidates)]
    heapq.heapify(heap)
    shared = []
    while heap:
        _, i, c = heapq.heappop(heap)
        score, saved, after = effect(c)                      # the old score may be out of date
        if saved <= 0:
            continue
        if heap and score < -heap[0][0]:
            heapq.heappush(heap, (-score, i, c))
            continue
        if copies <= limit:
            break
        shared.append(c)
        copies -= saved
        for m in above[c]:
            usable[m].append(c)
            n_keys[m], writes[m] = after[m]
    return Plan(shared, use_cover, copies / n_docs, copies <= limit, time.perf_counter() - start)
