"""E8. KeyWard with one part removed at a time (tree policy).

Some roles search much more than others (Zipf 0.99), and a tenth of the larger access classes gets 90% of the
permission changes. With equal weights the planner's weighting would change nothing. There are as many changes
as searches, the half-and-half mix of workload A of the YCSB benchmark: changes are rarer in practice, but the
effect of the change weights has to be visible to be judged."""
import numpy as np

from keyward import layouts
from keyward.metrics import zipf

from .common import Cell, say, table


def _content(layout):
    """What the keys hold, whatever they are called. Two layouts with the same content are the same plan."""
    return sorted(np.sort(d).tobytes() for d in layout.docs.values())


def run(run):
    for seed, budget in [(s, b) for s in run.s["seeds"] for b in run.s["ablation_budgets"]]:
        name = f"e8_ablation_b{budget}_s{seed}"
        if run.done(name):
            continue
        say(f"{name}: {run.s['ablation_docs']} documents, tree policy, budget {budget} copies, skewed searches and changes")
        rng = np.random.default_rng([8, seed])
        weight = zipf(100, 0.99, rng)
        cell = Cell(run, "tree", run.s["ablation_docs"], seed, role_weight=weight)
        classes = cell.policy.classes()
        groups = sorted(classes, key=lambda m: (-len(classes[m]), m))
        big = [m for m in groups if len(classes[m]) >= 20] or groups
        hot = {big[i] for i in rng.choice(len(big), max(1, len(big) // 10), replace=False)}
        n_hot = sum(len(classes[m]) for m in hot)
        change = {m: (0.9 * len(classes[m]) / n_hot if m in hot else 0.1 * len(classes[m]) / (cell.n_docs - n_hot))
                  for m in groups}
        cost, per_query = run.cost(), run.s["changes_per_query"]
        options = {
            "complete": dict(query_weight=weight, change_weight=change, changes_per_query=per_query),
            "no_set_cover": dict(query_weight=weight, change_weight=change, changes_per_query=per_query, use_cover=False),
            "no_search_weights": dict(change_weight=change, changes_per_query=per_query),
            "no_change_weights": dict(query_weight=weight),
        }
        for label, option in options.items():
            cell.add(layouts.keyward(cell.policy, budget, cost, name=label, **option))
        cell.add(layouts.classes(cell.policy, name="classes"), label="no_copies")
        single, ms = cell.one_client(list(cell.variants.values()))
        rows, keys = [], {label: _content(v.layout) for label, v in cell.variants.items()}
        for label, v in cell.variants.items():
            writes, times = cell.write_cost(v, run.s["write_changes"], change)
            ms.update({f"{label}|{kind}_ms": t for kind, t in times.items()})
            rows.append({"label": label, **cell.stats[label], **single[label], **writes,
                         "same_keys_as_complete": keys[label] == keys["complete"]})
        run.save(name, {"documents": cell.n_docs, "seed": seed, "budget": budget, "cost": cost, "rows": rows}, {**ms, "role": np.asarray(cell.test[2])})
        table(rows, [("variant", "label"), ("p50 ms", "p50"), ("p95 ms", "p95"), ("recall", "recall"), ("copies", "copies"),
                     ("keys/search", "keys_per_search"), ("grant", "commands_grant"), ("remove", "commands_remove"),
                     ("remove p50 ms", "remove_p50_ms"), ("same keys", "same_keys_as_complete")], name)
        for v in cell.variants.values():
            v.close()
        cell.store.clear()
