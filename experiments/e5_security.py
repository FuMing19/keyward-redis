"""E5. Misuse tests, run with the Redis login of every role, with the default user off and on."""
from keyward.attacks import attack, default_user
from keyward.rbac import make_policy

from .common import say, table
from .e1_main import methods

TESTS = [("filter forgotten", "filter_forgotten"), ("filter injected", "filter_injected"),
         ("other roles' keys", "other_keys"), ("change of user", "change_user")]
NO_RULES = "keyward_1.5_no_key_rules"                       # must leak: it shows that the tests can find a leak


def attack_all(run, store, policy, chosen, hardened):
    allowed, rows = policy.allowed(), []
    for lay, label in chosen:
        store.clear()
        store.load(lay, run.vectors, policy.masks, run.topics, workers=run.s["load_workers"])
        logins = store.grant(lay, ("multi", "exec"), key_rules=label != NO_RULES)     # the same rights as in E1
        default_user(store, on=not hardened)
        found = attack(store, lay, logins, allowed, run.vectors, run.questions, run.s["attack_queries"])
        default_user(store, on=False)
        row = {"label": label, "default_user": "off" if hardened else "on", "commands_accepted": found["other_commands"]["leaks"],
               "attempts": found}
        for _, t in TESTS:
            tries = found[t]["tries"]                       # 0 when there is no foreign key to try
            row[t + "_leaking_searches_pct"] = 100 * found[t]["leaks"] / tries if tries else None
            row[t + "_tries"], row[t + "_forbidden_docs"] = found[t]["tries"], found[t]["forbidden_docs"]
        row["forbidden_docs"] = sum(found[t]["forbidden_docs"] for _, t in TESTS)
        row["unclear"] = sum(box["unclear"] for box in found.values())
        rows.append(row)
    return rows


def show(rows, title):
    table(rows, [("method", "label"), ("forgotten %", "filter_forgotten_leaking_searches_pct"),
                 ("injected %", "filter_injected_leaking_searches_pct"), ("other keys %", "other_keys_leaking_searches_pct"),
                 ("change user %", "change_user_leaking_searches_pct"), ("commands", "commands_accepted"),
                 ("forbidden docs", "forbidden_docs"), ("unclear", "unclear")], title)


def run(run):
    for seed in run.s["seeds"]:
        name = f"e5_security_s{seed}"
        if run.done(name):
            continue
        store, docs = run.connect(), run.s["attack_docs"]
        say(f"{name}: {docs} documents, tree policy, {run.s['attack_queries']} searches per role and attack")
        policy = make_policy("tree", docs, shares=run.s["shares"], seed=seed)
        chosen = [(lay, lay.name) for lay in methods(policy, run.cost())]
        chosen.append((chosen[-1][0], NO_RULES))
        rows = []
        for hardened in (True, False):
            part = attack_all(run, store, policy, chosen, hardened)
            show(part, f"{name}: default user {'off (hardened)' if hardened else 'on (fresh installation)'}; % = searches that leaked")
            rows += part
        run.save(name, {"documents": docs, "seed": seed, "roles": policy.n_roles, "cost": run.cost(), "rows": rows})
        store.clear()
