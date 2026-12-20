"""Permission changes while other people are searching, and a server that is killed in the middle."""
import os
import shutil
import subprocess
import tempfile
import time

import numpy as np
import redis

from .rbac import bits
from .store import ADMIN, Session, Store, change, change_commands, fork, repair, role_filter, run_parallel, vsim


def concurrent_changes(store, policy, layout, logins, vectors, seconds, readers, way, snapshot, fault=False, ef=100, targets=24):
    """One writer takes a document away from role R and gives it back, again and again. Readers log in as
    R, and as a role K that keeps its permission, and search for exactly that document.

    Counted afterwards from the recorded times:
      after removal   R still received the document in a search sent after the removal was acknowledged
      missed          K did not receive the document, although it may read it all the time
      doubled         K received it from two keys (the merge step removes the second one)

    With fault=True every removal "forgets" one key, on purpose: this run must find returned documents,
    otherwise the test itself is broken."""
    rng = np.random.default_rng(6)
    order = [d for d in rng.permutation(policy.n_docs) if 2 <= policy.masks[d].bit_count() <= 60]
    cases = []
    for d in order[:targets]:
        have = [r for r in range(policy.n_roles) if policy.masks[d] >> r & 1]
        lose, keep = rng.choice(have, 2, replace=False)
        cases.append((int(d), int(lose), int(keep), policy.masks[d], policy.masks[d] & ~(1 << int(lose))))
    vec = [vectors[c[0]].tobytes() for c in cases]
    steps = [(change_commands(layout, c[0], v, c[3], c[4]), change_commands(layout, c[0], v, c[4], c[3]))
             for c, v in zip(cases, vec)]
    if way == "remove first":                               # one command after the other, removals before additions
        steps = [tuple(sorted(cmds, key=lambda x: x[0] != "VREM") for cmds in pair) for pair in steps]
    if fault:
        def forget(commands, role):
            left_out = next(c for c in commands if c[0] == "VREM" and c[1] in layout.opens[role])
            return [c for c in commands if c is not left_out]
        steps = [(forget(take, c[1]), give) for c, (take, give) in zip(cases, steps)]
    stop = fork.Event()
    gate = fork.Barrier(readers + 1, timeout=300)

    def writer():
        admin = Session(store.address, ADMIN, store.password)
        log, ms, i = [], [], 0
        try:
            gate.wait()
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                what = i // len(cases) % 2                  # take away from all cases in turn, then give back
                t = i % len(cases)
                begin = time.monotonic_ns()
                if fault:
                    admin.call(*steps[t][what])             # unchecked, because a document is already there
                else:
                    change(admin, steps[t][what], way == "transaction")
                done = time.monotonic_ns()
                log.append((t, what, begin, done))          # 0 = taken away, 1 = given back
                ms.append((done - begin) / 1e6)
                time.sleep(0.002)
                i += 1
        finally:
            stop.set()                                      # the readers stop too, even after an error
        return log, ms

    def reader(number):
        pick = np.random.default_rng([number, 3])
        sessions, log = {}, []
        gate.wait()
        while not stop.is_set():
            t = int(pick.integers(len(cases)))
            doc, lose, keep, _, _ = cases[t]
            side = int(pick.random() < 0.5)                 # 0 = the role that loses it, 1 = the role that keeps it
            role = keep if side else lose
            if role not in sessions:
                sessions[role] = store.session(logins[role])
            flt = role_filter(role) if layout.needs_filter[role] else None
            commands = [vsim(k, vec[t], 10, ef, flt) for k in layout.opens[role]]
            sent = time.monotonic_ns()
            if snapshot:
                replies = sessions[role].call(["MULTI"], *commands, ["EXEC"])[-1]
            else:
                replies = sessions[role].call(*commands)
            got = time.monotonic_ns()
            name = str(doc).encode()
            log.append((t, side, sent, got, sum(name in r[::2] for r in replies)))
        return log

    results = run_parallel(lambda n: writer() if n == 0 else reader(n), range(readers + 1), results=True)
    (events, ms), reads = results[0], [r for part in results[1:] for r in part]
    per_case = [[e for e in events if e[0] == t] for t in range(len(cases))]
    out = {"changes": len(events), "searches": len(reads), "change_p50_ms": float(np.percentile(ms, 50)),
           "change_p95_ms": float(np.percentile(ms, 95)), "commands_per_change": float(np.mean([len(c) for p in steps for c in p])),
           "search_p50_ms": float(np.percentile([(r[3] - r[2]) / 1e6 for r in reads], 50)),
           "searches_after_removal": 0, "returned_after_removal": 0, "searches_by_keeper": 0, "missed": 0, "doubled": 0}
    for t, side, sent, got, copies in reads:
        if side:
            out["searches_by_keeper"] += 1
            out["missed"] += copies == 0
            out["doubled"] += copies > 1
        else:
            last = None
            for event in per_case[t]:
                if event[2] < got:                          # started before this search ended
                    last = event
            if last and last[1] == 0 and last[3] <= sent:   # removal acknowledged before the search was sent
                out["searches_after_removal"] += 1
                out["returned_after_removal"] += copies > 0
    return out


class LocalRedis:
    """A private Redis server inside this container, so that it can be killed and restarted."""

    def __init__(self, port=7399, acl_file=True, password="local-test-only", fsync="always"):
        self.password = password
        self.folder, self.port = tempfile.mkdtemp(prefix="keyward-crash-"), port
        self.address, self.process = ("127.0.0.1", port), None
        self.options = ["--port", str(port), "--bind", "127.0.0.1", "--dir", self.folder, "--save", "",
                        "--appendonly", "yes", "--appendfsync", fsync, "--logfile", os.path.join(self.folder, "log")]
        if acl_file:
            path = os.path.join(self.folder, "users.acl")
            open(path, "w").close()
            self.options += ["--aclfile", path]
        self.start()

    def start(self):
        """Start the server and wait until it has read its files. Returns the seconds this took."""
        begin = time.perf_counter()
        self.process = subprocess.Popen([os.environ.get("REDIS_SERVER", "redis-server"), *self.options],
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while time.perf_counter() - begin < 300:
            for login in ((), (ADMIN, self.password)):      # open server, or hardened server
                try:
                    s = Session(self.address, *login)
                    reply = s.call(["PING"])[0]
                    s.close()
                    if reply == b"PONG":
                        return time.perf_counter() - begin
                except (redis.RedisError, OSError):         # not up yet, still loading, or login refused
                    pass
            time.sleep(0.01)
        raise RuntimeError("the private Redis server did not start")

    def kill(self):
        self.process.kill()                                 # SIGKILL, the same as kill -9
        self.process.wait()

    def close(self):
        if self.process.poll() is None:
            self.kill()
        shutil.rmtree(self.folder, ignore_errors=True)


def stored(admin):
    """What every key in the database really holds."""
    names = [k.decode() for k in admin.one("KEYS", "*")]
    return {key: {int(e) for e in admin.one("VRANGE", key, "-", "+", 10 ** 8)} for key in names}


def misplaced(layout, masks, real):
    """Documents that are not in exactly the keys their role set asks for."""
    want = {}
    for d, m in enumerate(masks):
        for k in layout.place(m):
            want.setdefault(k, set()).add(d)
    return {d for k in want.keys() | real.keys() for d in want.get(k, set()) ^ real.get(k, set())}


def crash_trials(policy, layout, vectors, topics, trials, atomic, password="local-test-only", port=7399):
    """Change permissions without pause, kill the server at a random moment, restart it, and compare
    every document's place with what was acknowledged. The one change in flight may be found fully old
    or fully new; anything between the two is a half-finished change."""
    server = LocalRedis(port, password=password)
    try:
        store = Store(server.address, password)
        store.load(layout, vectors, policy.masks, topics, workers=2)
        logins = store.grant(layout, ("multi", "exec"))     # the same rights as in the other experiments
        store.admin.one("BGREWRITEAOF")
        while b"aof_rewrite_in_progress:1" in store.admin.one("INFO", "persistence") or \
                b"aof_rewrite_scheduled:1" in store.admin.one("INFO", "persistence"):
            time.sleep(0.1)
        masks = list(policy.masks)
        several = [d for d, m in enumerate(policy.masks) if m.bit_count() > 1]
        rng, rows = np.random.default_rng(11), []
        for trial in range(trials):
            # Take a role away from a document, or give it back. Most of these changes need several commands, and
            # only a change with several commands can be left half-finished.
            plan, now = [], {}
            for _ in range(20000):
                d = several[int(rng.integers(len(several)))]
                full, old = policy.masks[d], now.get(d, masks[d])
                new = old ^ 1 << int(rng.choice(bits(full))) if old == full else full
                plan.append((d, old, new))
                now[d] = new

            def writer(_):
                admin, ms = Session(server.address, ADMIN, password), []
                try:
                    for d, old, new in plan:
                        commands = change_commands(layout, d, vectors[d].tobytes(), old, new, topics[d])
                        if not atomic:
                            commands.sort(key=lambda x: x[0] != "VREM")
                        begin = time.perf_counter()
                        change(admin, commands, atomic)
                        ms.append((time.perf_counter() - begin) * 1000)
                except (redis.ConnectionError, OSError):
                    pass
                return ms
            pause = float(rng.uniform(0.2, 1.0))

            def both(which):
                if which == 0:
                    return writer(0)
                time.sleep(pause)
                os.kill(server.process.pid, 9)
                return None
            ms = run_parallel(both, range(2), results=True)[0]
            acked = len(ms)
            server.process.wait()
            for d, old, new in plan[:acked]:
                masks[d] = new
            recovery = server.start()
            store = Store(server.address, password)
            flight = plan[acked] if acked < len(plan) else None
            real = stored(store.admin)
            wrong = misplaced(layout, masks, real)
            state = "no change in flight"
            if flight:
                d, old, new = flight
                at = {k for k in real if d in real[k]}
                state = "old" if at == set(layout.place(old)) else "new" if at == set(layout.place(new)) else "half"
                wrong.discard(d)
                if state == "new":
                    masks[d] = new
            rows.append({"trial": trial + 1, "killed_after_s": pause, "acknowledged": acked, "wrong_documents": len(wrong),
                         "in_flight": state, "recovery_s": recovery, "commands_in_flight":
                         len(change_commands(layout, flight[0], b"", flight[1], flight[2])) if flight else 0,
                         "change_p50_ms": float(np.median(ms)) if ms else None})
            for d in wrong | ({flight[0]} if state == "half" else set()):      # the next trial starts clean
                repair(store.admin, layout, d, vectors[d].tobytes(), masks[d], [k for k in real if d in real[k]], topics[d])
        return rows, server, store, logins, masks
    except BaseException:
        server.close()
        raise


def disk_use(layout, policy, vectors, port=7397):
    """Bytes on disk for one layout: the append-only file as written, and a snapshot."""
    server = LocalRedis(port, fsync="everysec")
    try:
        store = Store(server.address, server.password)
        store.load(layout, vectors, policy.masks, workers=2)
        folder = os.path.join(server.folder, "appendonlydir")
        log = sum(os.path.getsize(os.path.join(folder, f)) for f in os.listdir(folder))
        store.admin.one("SAVE")
        return {"append_only_mb": log / 1e6, "snapshot_mb": os.path.getsize(os.path.join(server.folder, "dump.rdb")) / 1e6}
    finally:
        server.close()


def rules_after_restart(policy, layout, vectors, questions, acl_file, port=7398):
    """Do the access rules survive a crash? With and without Redis's ACL file."""
    server = LocalRedis(port, acl_file)
    try:
        first = Session(server.address)
        first.one("ACL", "SETUSER", ADMIN, "on", ">" + server.password, "~*", "&*", "+@all")
        admin = Session(server.address, ADMIN, server.password)
        small = list(layout.docs)[:3]
        for key in small:
            for d in layout.docs[key][:50]:
                admin.one("VADD", key, "FP32", vectors[d].tobytes(), str(d), "NOQUANT")
        admin.one("ACL", "SETUSER", "default", "off")
        if acl_file:
            admin.one("ACL", "SAVE")
        server.kill()
        server.start()
        stranger = Session(server.address)
        reply = stranger.call(vsim(small[0], questions[0].tobytes(), 10, 50))[0]
        return not isinstance(reply, Exception) and len(reply) > 0
    finally:
        server.close()
