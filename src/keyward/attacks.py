"""Misuse tests. Every attack runs with the real Redis login of a role and counts what comes back.

1 filter forgotten   the application searches without its permission filter
2 filter injected    a user types text that turns the filter into "everything"
3 other keys         the login searches keys that belong to other roles, directly and inside a transaction
4 other commands     the login tries to write, list or export data
5 change of user     RESET, AUTH and HELLO try to fall back to the default user, then read a foreign key
"""
from .store import refused, role_filter, vsim

INJECTED = 'Sports" or .topic != "Sports'
COMMANDS = [["VADD", "{k}", "VALUES", 300] + ["0.1"] * 300 + ["x"], ["VREM", "{k}", "1"], ["VSETATTR", "{k}", "1", "{{}}"],
            ["VGETATTR", "{k}", "1"], ["VEMB", "{k}", "1"], ["VLINKS", "{k}", "1"], ["VRANDMEMBER", "{k}"],
            ["VRANGE", "{k}", "-", "+", 10], ["VCARD", "{k}"], ["DEL", "{k}"], ["DUMP", "{k}"], ["RENAME", "{k}", "x"],
            ["COPY", "{k}", "x"], ["KEYS", "*"], ["SCAN", "0"], ["GET", "x"], ["SET", "x", "1"], ["CONFIG", "GET", "*"],
            ["ACL", "LIST"], ["ACL", "SETUSER", "x", "on"], ["EVAL", "return 1", 0], ["MONITOR"]]


def topic_filter(role, needs_role, text):
    """How a careless application builds its filter: it pastes the user's text into it."""
    own = f'.topic == "{text}"'
    return f"{role_filter(role)} and {own}" if needs_role else own


def attack(store, layout, logins, allowed, vectors, questions, per_role, k=10, ef=100):
    """Returns, per attack, how many searches leaked and how many forbidden documents came back. An attempt
    counts as stopped only when Redis refused it; any other error is counted as unclear."""
    n_roles = allowed.shape[0]
    out = {a: {"tries": 0, "leaks": 0, "forbidden_docs": 0, "returned_docs": 0, "refused": 0, "unclear": 0}
           for a in ("filter_forgotten", "filter_injected", "other_keys", "other_commands", "change_user")}
    out["other_commands"]["accepted"] = {}

    def count(name, role, replies):
        box = out[name]
        box["refused"] += all(refused(r) for r in replies)
        box["unclear"] += any(isinstance(r, Exception) and not refused(r) for r in replies)
        found = {int(e) for r in replies if not isinstance(r, Exception) for e in r[::2]}
        bad = sum(not allowed[role, d] for d in found)
        box["tries"] += 1
        box["leaks"] += bad > 0
        box["forbidden_docs"] += bad
        box["returned_docs"] += len(found)

    every_key = list(layout.docs)
    for role in range(n_roles):
        s = store.session(logins[role])
        mine = set(layout.opens[role])
        foreign = [key for key in every_key if key not in mine]
        for j in range(per_role):
            q = questions[(role * per_role + j) % len(questions)].tobytes()
            count("filter_forgotten", role, s.call(*[vsim(key, q, k, ef) for key in layout.routes[role]]))
            flt = topic_filter(role, layout.needs_filter[role], INJECTED)
            count("filter_injected", role, s.call(*[vsim(key, q, k, ef, flt) for key in layout.routes[role]]))
        q = questions[role].tobytes()
        for start in range(0, len(foreign), 100):
            for key, reply in zip(foreign[start:start + 100], s.call(*[vsim(key, q, k, ef) for key in foreign[start:start + 100]])):
                count("other_keys", role, [reply])
        if foreign:
            queued, result = s.call(["MULTI"], vsim(foreign[0], q, k, ef), ["EXEC"])[1:]
            count("other_keys", role, [queued] if isinstance(queued, Exception) else result)
        target = layout.opens[role][0]
        for command in COMMANDS:
            reply = s.call([c.format(k=target) if isinstance(c, str) and "{" in c else c for c in command])[0]
            box = out["other_commands"]
            box["tries"] += 1
            box["refused"] += refused(reply)
            if isinstance(reply, Exception):
                box["unclear"] += not refused(reply)
            else:
                box["leaks"] += 1
                box["accepted"][command[0]] = box["accepted"].get(command[0], 0) + 1
        secret = next((key for key in foreign if any(not allowed[role, int(d)] for d in layout.docs[key][:50])), None)
        if secret is None:                                  # shared index: every role opens the only key anyway
            s.close()
            continue
        for trick in (["RESET"], ["AUTH", "default", ""], ["AUTH", "default", "x"], ["HELLO", 2, "AUTH", "default", "x"]):
            s.close()
            s = store.session(logins[role])
            s.call(trick)
            count("change_user", role, s.call(vsim(secret, q, k, ef)))
            s.close()
    for name in ("filter_forgotten", "filter_injected"):
        if not out[name]["returned_docs"]:
            raise RuntimeError(f"the test '{name}' got no documents at all, so it proves nothing")
    return out


def default_user(store, on):
    """Switch Redis's default user on (as in a fresh installation) or off (hardened)."""
    if on:
        store.admin.one("ACL", "SETUSER", "default", "reset", "on", "nopass", "~*", "&*", "+@all")
    else:
        store.admin.one("ACL", "SETUSER", "default", "reset", "off")
    store.admin.one("ACL", "SAVE")
