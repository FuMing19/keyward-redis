"""E1. Main comparison at full size. On the tree policy also with more and more clients (E3b). E7: searches mixed
with permission changes.

One index per access class is left out on the ERBAC policy, where one search would visit over a thousand keys."""
import numpy as np

from keyward import layouts

from .common import Cell, one_by_one, say, table

COLUMNS = [("method", "label"), ("p50", "p50"), ("p95", "p95"), ("p99", "p99"), ("recall", "recall"), ("copies", "copies"),
           ("MB", "memory_mb"), ("keys", "keys_per_search"), ("8 cl: /s", "qps8"), ("p95", "p95_8"), ("CPU", "redis_cpu_ms"),
           ("grant", "commands_grant"), ("remove", "commands_remove"), ("leaks", "forbidden")]
LEGEND = ("p50, p95, p99 and CPU in ms per search; keys = keys per search; 8 cl = 8 clients at once, searches per second and p95; "
          "grant, remove = commands per change; leaks = forbidden documents returned")


def methods(policy, cost, with_classes=True):
    yield layouts.shared(policy)
    yield layouts.per_role(policy)
    yield layouts.honeybee(policy, 1.5)
    yield layouts.sieve(policy, 1.5)
    if with_classes:
        yield layouts.classes(policy)
    yield layouts.keyward(policy, 1.1, cost, name="keyward_1.1")
    yield layouts.keyward(policy, 1.5, cost, name="keyward_1.5")


def measure(cell, counts=(8,), curve=False, mixes=()):
    """Time every loaded method: with search threads for all keys, and with small keys in the main thread."""
    s, rows = cell.s, {}
    modes = {"threads": 0, "small_keys_main_thread": s["small_key"]}
    cell.snapshot_of("keyward_1.5")
    trial = [v.copy(label=f"{name}|{mode}", small=limit) for mode, limit in modes.items()
             for name, v in cell.variants.items() if not (v.snapshot and limit)]      # MULTI/EXEC knows one mode only
    say("  one client, all methods in turns")
    single, arrays = cell.one_client(trial)
    for v in trial:
        name, mode = v.label.split("|")
        rows.setdefault(mode, {})[name] = {"label": name, **cell.stats[name], **single[v.label]}
    say(f"  {' and '.join(map(str, counts))} clients at once, all methods in turns")
    many = cell.many_clients(trial, (8,))
    more = [c for c in counts if c != 8]
    if more:                                                # one index per class opens too many keys for this test
        many.update(cell.many_clients([v for v in trial if not v.label.startswith("classes")], more))
    sweeps = []
    for (label, clients), result in sorted(many.items()):
        name, mode = label.split("|")
        sweeps.append({"label": name, "mode": mode, **result})
        if clients == 8:
            rows[mode][name].update({f"{f}{e}": result[f] for f, e in (("qps", "8"), ("mean", "_8"), ("p50", "_8"), ("p95", "_8"), ("p99", "_8"))})
    out = {"rows": rows, "clients": sweeps,
           "equal_effort": cell.equal_effort([m for m in ("per_role", "keyward_1.1", "keyward_1.5") if m in cell.variants])}
    if curve:
        say("  accuracy against time")
        out["effort_curve"] = cell.effort_curve()
    say("  permission changes")
    for name, v in cell.variants.items():
        if not v.snapshot:
            cost, ms = cell.write_cost(v, s["write_changes"])
            arrays.update({f"{name}|{kind}_ms": t for kind, t in ms.items()})
            for mode in rows:
                rows[mode][name].update(cost)
    if mixes:
        say("  searches mixed with permission changes, 8 clients")
        normal = trial[:len(cell.variants)]                 # the first part of the list: threads for every key
        for share in mixes:
            result = cell.many_clients(normal, (8,), share)
            out.setdefault("mixed", []).extend({"label": v.label.split("|")[0], "share": share, **result[v.label, 8]} for v in normal)
    for v in trial:
        v.close()
    return out, arrays


def show(result):
    for mode, rows in result["rows"].items():
        table(list(rows.values()), COLUMNS, f"{result['experiment']}: {mode.replace('_', ' ')}")
    say("  " + LEGEND)
    table(result["equal_effort"], [("method", "label"), ("total EF allowed", "total_ef"), ("EF really spent", "spent_ef"), ("recall", "recall")],
          f"{result['experiment']}: accuracy with the same total search effort")
    if result.get("mixed"):
        table(result["mixed"], [("method", "label"), ("share of changes", "share"), ("searches/s", "qps"), ("changes/s", "changes_per_s"),
                                ("search p95 ms", "p95"), ("change p95 ms", "change_p95_ms")], f"{result['experiment']}: searches and changes mixed")


def run_cell(run, name, kind, docs, seed, with_classes=True, **options):
    if run.done(name):
        return
    say(f"{name}: {docs} documents, {kind} policy, seed {seed}")
    cell = Cell(run, kind, docs, seed)
    share = cell.allowed.mean(axis=1)
    say(f"  {cell.policy.n_roles} roles, {len(cell.policy.classes())} access classes, "
        f"a role reads {share.mean() * 100:.1f}% of the documents on average")
    for lay in methods(cell.policy, run.cost(), with_classes):
        cell.add(lay)
    not_run = None
    if not with_classes:
        lay = layouts.classes(cell.policy)
        not_run = {"label": lay.name, "keys": len(lay.docs), "keys_per_search": float(np.mean([len(r) for r in lay.routes]))}
        say(f"  classes        not run: {not_run['keys']:,} keys, and one search would visit {not_run['keys_per_search']:,.0f} of them")
    result, arrays = measure(cell, **options)
    roles = np.asarray(cell.test[2])
    run.save(name, {"policy": kind, "documents": docs, "seed": seed, "roles": cell.policy.n_roles, "cost": run.cost(),
                    "classes": len(cell.policy.classes()), "readable_share": float(share.mean()), "not_run": not_run, **result},
             {**arrays, "role": roles, "readable_share": share[roles]})
    show(run.load_result(name))
    cell.store.clear()


def cells(run, seeds):
    def cell(name, kind, seed):
        tree = kind == "tree"
        run_cell(run, name, kind, run.s["main_docs"], seed, with_classes=tree, curve=True,
                 counts=run.s["client_counts"] if tree else (8,), mixes=run.s["change_shares"])
    names = [(f"e1_{kind}_s{seed}", kind, seed) for seed in seeds for kind in run.s["main_policies"]]
    one_by_one(run, [(n[0], lambda n=n: cell(*n)) for n in names])


def run(run):
    cells(run, run.s["seeds"])


def more_seeds(run):
    """The main comparison again with more random seeds, after everything else is safe."""
    cells(run, run.s["extra_seeds"])
