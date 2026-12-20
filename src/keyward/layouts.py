"""Every compared method, described the same way: which keys exist, what they hold, who may open them.

  shared      one index for everyone, and a filter in every search
  per_role    one index per role
  classes     one index per access class, no copies
  honeybee    our re-implementation of Algorithm 1 of HoneyBee (no public code was found)
  sieve       our re-implementation of SIEVE's greedy choice of extra indexes (VLDB 2025)
  keyward     this work
"""
import math
import time
from dataclasses import dataclass, field

import numpy as np

from .planner import plan_keys
from .rbac import bits


@dataclass
class Layout:
    name: str
    docs: dict                  # key -> documents stored under it
    routes: list                # role -> keys one search visits
    opens: list                 # role -> keys its Redis login may open
    needs_filter: list          # role -> True when only a filter keeps the role inside its rights
    place: object               # role set -> keys that must hold a document with that role set
    tagged: bool                # documents carry their role list, which the filter reads
    seconds: float              # planning time
    ef_scale: dict = field(default_factory=dict)
    info: dict = field(default_factory=dict)

    def copies(self, n_docs):
        return sum(len(d) for d in self.docs.values()) / n_docs


def _collect(policy, place):
    groups = {}
    for mask, docs in policy.classes().items():
        for key in place(mask):
            groups.setdefault(key, []).append(docs)
    return {k: np.concatenate(v) for k, v in sorted(groups.items())}


def shared(policy, name="shared"):
    key = f"{name}:all"
    roles = range(policy.n_roles)
    return Layout(name, {key: np.arange(policy.n_docs)}, [[key] for _ in roles], [[key] for _ in roles],
                  [True] * policy.n_roles, lambda mask: (key,), True, 0.0)


def per_role(policy, name="per_role"):
    def place(mask):
        return tuple(f"{name}:r{r}" for r in bits(mask))
    docs = _collect(policy, place)
    own = [[f"{name}:r{r}"] for r in range(policy.n_roles)]
    return Layout(name, docs, own, own, [False] * policy.n_roles, place, False, 0.0)


def classes(policy, name="classes"):
    start = time.perf_counter()
    number = {m: i for i, m in enumerate(sorted(policy.classes()))}

    def place(mask):
        return (f"{name}:c{number.setdefault(mask, len(number))}",)
    docs = _collect(policy, place)
    routes = [[] for _ in range(policy.n_roles)]
    for mask in policy.classes():
        for r in bits(mask):
            routes[r].append(place(mask)[0])
    return Layout(name, docs, routes, routes, [False] * policy.n_roles, place, False,
                  time.perf_counter() - start)


def _class_table(policy):
    masks = list(policy.classes())
    size = np.array([len(policy.classes()[m]) for m in masks], float)
    table = np.zeros((len(masks), policy.n_roles), bool)
    for i, m in enumerate(masks):
        table[i, bits(m)] = True
    return masks, size, table


def honeybee_partitions(policy, budget, overshoot=0.06):
    """Greedy splitting. Start with one partition that serves all roles. Take the largest
    partition with several roles, open an empty one, and move roles over one by one: always the
    role with the best drop in log(size) cost per added copy. Stop moving when nothing helps, the
    budget is used up, or the source is no longer the largest. The paper reports that the last
    step may pass the budget by up to 6%, so the same margin is allowed here. If the largest
    partition cannot be improved, we go on to the next largest (the paper leaves this open)."""
    _, size, table = _class_table(policy)
    limit = budget * policy.n_docs
    parts = [list(range(policy.n_roles))]
    count = [table.sum(1)]
    docs = [float(size.sum())]
    total, closed = docs[0], set()
    while total < limit:
        open_parts = [j for j in range(len(parts)) if len(parts[j]) > 1 and j not in closed]
        if not open_parts:
            break
        j = max(open_parts, key=lambda i: docs[i])
        new, new_count, new_docs = [], np.zeros(len(size), int), 0.0
        while len(parts[j]) > 1:
            rivals = [docs[i] for i in open_parts if i != j] + ([new_docs] if len(new) > 1 else [])
            if new and rivals and max(rivals) > docs[j]:
                break
            roles = np.array(parts[j])
            src = docs[j] - (size * (count[j] == 1)) @ table[:, roles]
            dst = new_docs + (size * (new_count == 0)) @ table[:, roles]
            before = len(roles) * math.log(docs[j]) + (len(new) * math.log(new_docs) if new else 0.0)
            after = (len(roles) - 1) * np.log(np.maximum(src, 1)) + (len(new) + 1) * np.log(np.maximum(dst, 1))
            gain, growth = before - after, src + dst - docs[j] - new_docs
            ok = (gain > 1e-9) & (total + growth <= limit * (1 + overshoot))
            if not ok.any():
                break
            score = np.where(growth > 0, gain / np.maximum(growth, 1e-9), 1e12 * np.maximum(gain, 0))
            x = int(np.argmax(np.where(ok, score, -np.inf)))
            role = int(roles[x])
            parts[j].remove(role)
            new.append(role)
            count[j] = count[j] - table[:, role]
            new_count = new_count + table[:, role]
            total += growth[x]
            docs[j], new_docs = float(src[x]), float(dst[x])
        if new:
            parts.append(new)
            count.append(new_count)
            docs.append(new_docs)
        else:
            closed.add(j)
    return parts


def honeybee(policy, budget, name="honeybee"):
    start = time.perf_counter()
    parts = honeybee_partitions(policy, budget)
    seconds = time.perf_counter() - start
    home = {r: j for j, p in enumerate(parts) for r in p}

    def place(mask):
        return tuple(f"{name}:p{j}" for j in sorted({home[r] for r in bits(mask)}))
    docs = _collect(policy, place)
    own = [[f"{name}:p{home[r]}"] for r in range(policy.n_roles)]
    pure = [len(docs.get(own[r][0], ())) == sum(len(d) for m, d in policy.classes().items() if m >> r & 1)
            for r in range(policy.n_roles)]
    return Layout(name, docs, own, own, [not p for p in pure], place, True, seconds,
                  info={"partitions": len(parts)})


def sieve(policy, budget, query_weight=None, name="sieve", cor=0.5):
    """SIEVE keeps the full index and adds indexes for frequent filters. Here a filter is
    "documents of role r". Cost of searching index h for filter f: log|h| * (|h|/|f|)^0.5. Each step
    adds the index with the largest weighted drop in cost per stored copy, while it fits the budget.
    SIEVE's brute-force branch needs a ready-made filter bitmap, which Redis does not offer, so it is
    left out. All indexes use the same M here, so an index's size is its number of documents."""
    start = time.perf_counter()
    weight = np.full(policy.n_roles, 1 / policy.n_roles) if query_weight is None else np.asarray(query_weight)
    _, size, table = _class_table(policy)
    card = np.maximum(size @ table, 1)
    inside = (table.T.astype(float) * size) @ (~table).astype(float) == 0      # [f, h]: docs(f) in docs(h)
    cost = np.where(inside, np.log(np.maximum(card, 2))[None, :] * (card[None, :] / card[:, None]) ** cor, np.inf)
    base = math.log(policy.n_docs) * (policy.n_docs / card) ** cor
    best, chosen, used = base.copy(), [], float(policy.n_docs)
    while True:
        gain = (weight[:, None] * np.maximum(best[:, None] - cost, 0)).sum(0)
        ok = (used + card <= budget * policy.n_docs) & (gain > 1e-12)
        ok[chosen] = False
        if not ok.any():
            break
        h = int(np.argmax(np.where(ok, gain / card, -np.inf)))
        chosen.append(h)
        used += card[h]
        best = np.minimum(best, cost[:, h])
    seconds = time.perf_counter() - start
    picked = set(chosen)

    def place(mask):
        return (f"{name}:all",) + tuple(f"{name}:r{r}" for r in bits(mask) if r in picked)
    docs = _collect(policy, place)
    routes, needs = [], []
    for f in range(policy.n_roles):
        options = [(cost[f, h], h) for h in chosen if np.isfinite(cost[f, h])]
        h = min(options)[1] if options and min(options)[0] < base[f] else None
        routes.append([f"{name}:all" if h is None else f"{name}:r{h}"])
        needs.append(h is None or card[h] != card[f])
    scale = {k: math.log(max(len(d), 2)) / math.log(policy.n_docs) for k, d in docs.items()}
    return Layout(name, docs, routes, routes, needs, place, True, seconds, ef_scale=scale,
                  info={"extra_indexes": len(chosen)})


def keyward(policy, budget, cost, query_weight=None, change_weight=None, changes_per_query=0.0,
            use_cover=True, name="keyward"):
    weight = np.full(policy.n_roles, 1 / policy.n_roles) if query_weight is None else query_weight
    sizes = {m: len(d) for m, d in policy.classes().items()}
    plan = plan_keys(sizes, budget, cost, weight, change_weight, changes_per_query, use_cover)
    label = {s: f"{name}:s{i}" for i, s in enumerate(plan.shared)}

    def place(mask):
        return tuple(label.get(s) or f"{name}:r{s.bit_length() - 1}" for s in plan.place(mask))
    docs = _collect(policy, place)
    opens = [[f"{name}:r{r}"] for r in range(policy.n_roles)]      # a role's own key, even if empty now
    for s, key in label.items():
        for r in bits(s):
            opens[r].append(key)
    routes = [[k for k in keys if k in docs] for keys in opens]
    return Layout(name, docs, routes, opens, [False] * policy.n_roles, place, False, plan.seconds,
                  info={"shared_keys": len(plan.shared), "reached_budget": plan.reached})
