"""E2. What each extra copy buys: KeyWard and HoneyBee with a growing storage budget (tree policy)."""
import numpy as np

from keyward import layouts

from .common import Cell, say, table


def run(run):
    for seed in run.s["seeds"]:
        name = f"e2_budget_s{seed}"
        if run.done(name):
            continue
        say(f"{name}: {run.s['budget_docs']} documents, tree policy")
        cell = Cell(run, "tree", run.s["budget_docs"], seed)
        for b in run.s["budgets"]:
            cell.add(layouts.honeybee(cell.policy, b, name=f"honeybee_{b}"))
            cell.add(layouts.keyward(cell.policy, b, run.cost(), name=f"keyward_{b}"))
        single, ms = cell.one_client(list(cell.variants.values()))
        rows = [{"label": n, "method": n.split("_")[0], "budget": float(n.split("_")[1]), **cell.stats[n], **single[n]}
                for n in cell.variants]
        run.save(name, {"documents": run.s["budget_docs"], "seed": seed, "cost": run.cost(), "rows": rows},
                 {**ms, "role": np.asarray(cell.test[2])})
        table(rows, [("method", "label"), ("copies", "copies"), ("memory MB", "memory_mb"), ("p50 ms", "p50"),
                     ("p95 ms", "p95"), ("recall", "recall"), ("keys/search", "keys_per_search")], name)
        for v in cell.variants.values():
            v.close()
        cell.store.clear()
