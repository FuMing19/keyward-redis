"""E6. Permission changes while others search (E6a), and after the server is killed (E6b)."""
import numpy as np

from keyward import layouts
from keyward.attacks import attack
from keyward.changes import concurrent_changes, crash_trials, disk_use, rules_after_restart
from keyward.rbac import make_policy

from .common import say, table
from .e1_main import methods


SETTINGS = [                                                # label, layout, way of changing, snapshot search, fault
    ("KeyWard, one transaction, plain search", "keyward", "transaction", False, False),
    ("KeyWard, one transaction, snapshot search", "keyward", "transaction", True, False),
    ("KeyWard, step by step, removing first", "keyward", "remove first", False, False),
    ("KeyWard, step by step, adding first", "keyward", "add first", False, False),
    ("KeyWard, one removal left out on purpose", "keyward", "transaction", False, True),
    ("Shared index + filter, one command", "shared", "transaction", False, False)]


def concurrent(run):
    for seed in run.s["seeds"]:
        name = f"e6_changes_s{seed}"
        if run.done(name):
            continue
        store, docs = run.connect(), run.s["change_docs"]
        say(f"{name}: {docs} documents, {run.s['readers']} readers, {run.s['change_seconds']} s per setting")
        policy = make_policy("tree", docs, shares=run.s["shares"], seed=seed)
        rows = []
        for label, kind, way, snapshot, fault in SETTINGS:
            lay = layouts.shared(policy) if kind == "shared" else layouts.keyward(policy, 1.5, run.cost(), name="keyward_1.5")
            store.clear()
            store.load(lay, run.vectors, policy.masks, workers=run.s["load_workers"])
            logins = store.grant(lay, ("multi", "exec"))
            rows.append({"label": label, "layout": kind, "way": way, "snapshot": snapshot, "fault": fault,
                         **concurrent_changes(store, policy, lay, logins, run.vectors, run.s["change_seconds"],
                                              run.s["readers"], way, snapshot, fault)})
        run.save(name, {"documents": docs, "seed": seed, "cost": run.cost(), "rows": rows})
        table(rows, [("change, search", "label"), ("changes", "changes"), ("after removal", "searches_after_removal"),
                     ("returned", "returned_after_removal"), ("by keeper", "searches_by_keeper"), ("missed", "missed"),
                     ("doubled", "doubled"), ("change p50", "change_p50_ms"), ("search p50", "search_p50_ms")], name)
        say("  after removal = searches sent after a removal was acknowledged; returned = the document still came back; "
            "by keeper = searches by a role that keeps its right; times in ms")
        store.clear()


def crash(run):
    name = "e6_crash"
    if run.done(name):
        return
    run.connect()
    docs, trials = run.s["crash_docs"], run.s["crash_trials"]
    say(f"{name}: {docs} documents, {trials} crashes for each way of changing permissions")
    policy = make_policy("tree", docs, shares=run.s["shares"], seed=1)
    lay = layouts.keyward(policy, 1.5, run.cost(), name="keyward_1.5")
    rows, leaks, attempts = [], None, None
    for atomic in (True, False):
        part, server, store, logins, masks = crash_trials(policy, lay, run.vectors[:docs], run.topics, trials, atomic)
        try:
            if atomic:                                      # the misuse tests again, on the server that was killed
                now = type(policy)(policy.kind, policy.n_roles, masks)
                found = attack(store, lay, logins, now.allowed(), run.vectors, run.questions, 3)
                attempts, leaks = found, {k: v["forbidden_docs"] for k, v in found.items()}
                leaks |= {"commands_accepted": found["other_commands"]["leaks"], "unclear": sum(v["unclear"] for v in found.values())}
        finally:
            server.close()
        rows += [{"way": "one transaction" if atomic else "step by step, removing first", **r} for r in part]
    open_again = {"with ACL file": rules_after_restart(policy, lay, run.vectors, run.questions, True),
                  "without ACL file": rules_after_restart(policy, lay, run.vectors, run.questions, False)}
    totals = []
    for way in ("one transaction", "step by step, removing first"):
        mine = [r for r in rows if r["way"] == way]
        totals.append({"way": way, "crashes": len(mine), "acknowledged": sum(r["acknowledged"] for r in mine),
                       "wrong_documents": sum(r["wrong_documents"] for r in mine),
                       "half": sum(r["in_flight"] == "half" for r in mine), "old": sum(r["in_flight"] == "old" for r in mine),
                       "new": sum(r["in_flight"] == "new" for r in mine),
                       "several_commands": sum(r["commands_in_flight"] > 1 for r in mine),
                       "recovery_s": float(np.mean([r["recovery_s"] for r in mine])),
                       "change_p50_ms": float(np.median([r["change_p50_ms"] for r in mine if r["change_p50_ms"]]))})
    run.save(name, {"documents": docs, "cost": run.cost(), "rows": rows, "totals": totals, "attacks_after_crash": leaks, "attempts_after_crash": attempts,
                    "data_open_to_strangers_after_crash": open_again})
    table(totals, [("permission change", "way"), ("crashes", "crashes"), ("acknowledged", "acknowledged"),
                   ("wrong docs", "wrong_documents"), ("several commands in flight", "several_commands"), ("half-done", "half"), ("found old", "old"), ("found new", "new"),
                   ("restart s", "recovery_s"), ("change p50 ms", "change_p50_ms")], name)
    say("  every change was written to disk before Redis acknowledged it (append-only file, fsync always)")
    say(f"forbidden documents in the misuse tests after the last crash: {leaks}")
    say(f"can a stranger without a login read data after a crash? {open_again}")


def disk(run):
    name = "e6_disk"
    if run.done(name):
        return
    run.connect()
    docs = run.s["crash_docs"]
    policy = make_policy("tree", docs, shares=run.s["shares"], seed=1)
    rows = [{"label": lay.name, "copies": lay.copies(docs), **disk_use(lay, policy, run.vectors)} for lay in methods(policy, run.cost())]
    run.save(name, {"documents": docs, "cost": run.cost(), "rows": rows})
    table(rows, [("method", "label"), ("copies", "copies"), ("append-only file MB", "append_only_mb"), ("snapshot MB", "snapshot_mb")],
          f"{name}: disk space for {docs} documents, tree policy")


def run(run):
    concurrent(run)
    crash(run)
    disk(run)
