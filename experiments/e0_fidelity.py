"""E0. Before anything is compared: measure the cost model on this machine, and check that our
version of HoneyBee does what its paper describes."""
import time

import numpy as np
from scipy.optimize import nnls

from keyward.layouts import Layout, honeybee_partitions
from keyward.rbac import Policy, make_policy, to_mask
from keyward.store import vadd, vsim

from .common import say, table

PUBLISHED = {"tree": 3.5, "erbac": 7.0, "uniform": 3.8}      # role-partition storage, Table 1 of HoneyBee


def hand_cases():
    """The cases of docs/hand-worked-case.md, small enough to check by hand."""
    a, b, c = 0, 1, 2
    first = Policy("hand", 3, [to_mask([a, b])] * 6 + [to_mask([c])] * 6)
    second = Policy("hand", 2, [to_mask([a])] * 4 + [to_mask([a, b])] * 4 + [to_mask([b])] * 4)
    third = Policy("hand", 3, [to_mask([a])] * 4 + [to_mask([b])] * 6 + [to_mask([c])] * 8)
    checks = [
        ("A and B read documents 1-6, C reads 7-12, budget 1.5", first, 1.5, [[a, b], [c]]),
        ("A reads 1-8, B reads 5-12, budget 1.5", second, 1.5, [[a], [b]]),
        ("A reads 1-8, B reads 5-12, budget 1.2", second, 1.2, [[a, b]]),
        ("A reads 1-4, B reads 5-10, C reads 11-18, budget 1.5", third, 1.5, [[a], [b], [c]]),
    ]
    rows = []
    for text, policy, budget, expected in checks:
        found = sorted(sorted(p) for p in honeybee_partitions(policy, budget))
        rows.append({"case": text, "expected": str(expected), "found": str(found), "ok": found == sorted(expected)})
    return rows


def calibrate(run):
    """Time one search in keys of different sizes and fit a + b*log2(size); time one write."""
    name = "e0_calibration"
    if run.done(name):
        return
    store = run.connect()
    store.clear()
    admin, rows = store.admin, []
    sizes = [n for n in (128, 512, 2048, 8192, 32768) if n <= len(run.vectors) and n <= run.s["main_docs"]]
    for n in sizes:
        lay = Layout("cal", {f"cal:{n}": np.arange(n)}, [], [], [], None, False, 0.0)
        store.load(lay, run.vectors, None, workers=run.s["load_workers"])
    for n in sizes:
        ms = []
        for q in run.questions[:300]:
            start = time.perf_counter()
            admin.call(vsim(f"cal:{n}", q.tobytes(), 10, 20))
            ms.append((time.perf_counter() - start) * 1000)
        rows.append({"documents": n, "ms": float(np.median(ms))})
    x, y = np.log2(1 + np.array([r["documents"] for r in rows])), np.array([r["ms"] for r in rows])
    plain = np.polyfit(x, y, 1)                             # kept for the record; it may go below zero
    (a, b), _ = nnls(np.column_stack([np.ones_like(x), x]), y)
    a, b = float(a), max(float(b), 1e-4)
    key, ms = f"cal:{sizes[-1]}", []
    for d in range(200):
        v = run.questions[300 + d].tobytes()
        start = time.perf_counter()
        admin.call(vadd(key, 10 ** 7 + d, v))
        admin.call(["VREM", key, str(10 ** 7 + d)])
        ms.append((time.perf_counter() - start) * 500)
    w = float(np.median(ms))
    store.clear()
    for r in rows:
        r["model_ms"] = a + b * float(np.log2(1 + r["documents"]))
    run.save(name, {"cost": [a, b, w], "rows": rows, "fit_without_limits": [float(plain[1]), float(plain[0])],
                    "largest_error_ms": max(abs(r["ms"] - r["model_ms"]) for r in rows)})
    table(rows, [("documents in key", "documents"), ("measured ms", "ms"), ("model ms", "model_ms")],
          f"cost model: {a:.3f} + {b:.4f} * log2(size) ms per key searched, {w:.3f} ms per write")


def run(run):
    calibrate(run)
    name = "e0_fidelity"
    if run.done(name):
        return
    cases = hand_cases()
    ratios = []
    for kind, published in PUBLISHED.items():
        ours = [make_policy(kind, run.s["main_docs"], shares=0, seed=s).role_copies() for s in (1, 2, 3)]
        ratios.append({"policy": kind, "published": published, "ours": float(np.mean(ours)),
                       "sd": float(np.std(ours, ddof=1))})
    run.save(name, {"hand_cases": cases, "ratios": ratios})
    table(cases, [("hand-worked case", "case"), ("expected", "expected"), ("found", "found"), ("same", "ok")],
          "our HoneyBee on small cases that can be checked by hand")
    table(ratios, [("policy", "policy"), ("published", "published"), ("ours", "ours"), ("sd over 3 seeds", "sd")],
          "copies per document with one index per role (a check of the permission generators; pass mark: tree within 15%)")
    if not all(c["ok"] for c in cases):
        raise SystemExit("our HoneyBee fails a hand-worked case: stop and repair it")
    say("the latency part of E0 (HoneyBee faster than the shared index on the tree policy) is read from E1")
