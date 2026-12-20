"""Shared parts of all experiments: settings, saved results, tuning and timing."""
import hashlib
import json
import os
import platform
import sys
import time
import traceback
from dataclasses import dataclass, field
from importlib.metadata import version

import numpy as np
import redis

from keyward import data
from keyward.metrics import Truth, summary
from keyward.rbac import bits, make_policy
from keyward.store import ADMIN, Session, Store, change, change_commands, ef_for, fork, merge, role_filter, run_parallel, vsim

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EF_GRID = [10, 15, 20, 30, 50, 80, 120, 200, 400, 800]
FILTER_EF_GRID = [round(50 * 1.4 ** i) for i in range(21)]       # 50, 70, 98, ... 41,833


class Run:
    """Settings of one run (quick or full) and the folder its results go to."""

    def __init__(self, mode):
        self.mode = mode
        path = os.path.join(ROOT, "config", mode + ".json")
        with open(path, encoding="utf8") as f:
            text = f.read()
        self.s = json.loads(text)
        fixed = {k: v for k, v in self.s.items() if "seeds" not in k}      # more seeds may be added later
        self.settings_hash = hashlib.sha256(json.dumps(fixed, sort_keys=True).encode()).hexdigest()[:16]
        # read once, at the start: a file that is edited during the run was not part of it
        self.code_hash, self.commit = code_hash(), git_commit()
        self.codes = {f"e{n}_": code_hash(f"e{n}_") for n in range(10)}      # e9: announced extras
        self.raw = os.path.join(ROOT, "results", mode, "raw")
        os.makedirs(self.raw, exist_ok=True)
        self.address = address()
        self.store = None

    def connect(self):
        if self.store is None:
            self.store = patient_store(self.address)
            self.vectors, topic, self.questions = data.load(os.environ.get("DATA_DIR", os.path.join(ROOT, "data")))
            self.topics = [data.TOPICS[t] for t in topic]
        return self.store

    def path(self, name, ext=".json"):
        return os.path.join(self.raw, name + ext)

    def done(self, name):
        """True when this part is already finished with the same settings and code, so a stopped run can go on.
        A result made with other settings or code is kept in results/<mode>/replaced, and the part runs again."""
        if not os.path.exists(self.path(name)):
            return False
        old = self.load_result(name)
        if (old["settings_hash"], old["code_hash"]) == (self.settings_hash, self.codes[name[:3]]):
            say(f"{name}: already done on {old['finished']}, skipped")
            return True
        folder = os.path.join(ROOT, "results", self.mode, "replaced", time.strftime("%Y%m%d_%H%M%S"))
        os.makedirs(folder, exist_ok=True)
        for ext in (".json", ".npz"):
            if os.path.exists(self.path(name, ext)):
                os.replace(self.path(name, ext), os.path.join(folder, name + ext))
        say(f"{name}: the saved result was made with other settings or code. It is kept in {os.path.relpath(folder, ROOT)}; running again")
        return False

    def save(self, name, result, arrays=None):
        result = {"experiment": name, "settings_hash": self.settings_hash, "code_hash": self.codes[name[:3]],
                  "git_commit": self.commit, "finished": time.strftime("%Y-%m-%d %H:%M:%S %z"), **result}
        if arrays:
            np.savez_compressed(self.path(name, ".npz"), **arrays)
        with open(self.path(name) + ".part", "w", encoding="utf8") as f:
            json.dump(result, f, indent=1)
        os.replace(self.path(name) + ".part", self.path(name))

    def load_result(self, name):
        with open(self.path(name), encoding="utf8") as f:
            return json.load(f)

    def cost(self):
        return tuple(self.load_result("e0_calibration")["cost"])


def address():
    return os.environ.get("REDIS_HOST", "redis"), int(os.environ.get("REDIS_PORT", "6379"))


def patient_store(address, seconds=60):
    """Connect, and wait a little when Redis is still starting (for example after it was restarted)."""
    end = time.time() + seconds
    while True:
        try:
            return Store(address, os.environ.get("KEYWARD_ADMIN_PASSWORD", "local-test-only"))
        except (redis.ConnectionError, OSError) as error:
            if isinstance(error, redis.AuthenticationError) or time.time() > end:
                raise
            time.sleep(1)


def code_hash(part=None):
    """Fingerprint of the code that produces one result (its experiment and everything it uses), or of all code
    that measures. The report builder and the runner are left out, because they measure nothing."""
    only = {"attacks.py": ("e5", "e6"), "changes.py": ("e6",),       # used by these experiments alone
            "e1_main.py": ("e1", "e3", "e4", "e5", "e6")}
    h = hashlib.sha256()
    for folder in ("src/keyward", "experiments"):
        for name in sorted(os.listdir(os.path.join(ROOT, folder))):
            shared = folder == "src/keyward" or name in ("common.py", "e1_main.py")
            if part and name in only:
                shared = part[:2] in only[name]
            mine = name[:1] == "e" and name[1:2].isdigit() and (part is None or name[:3] == part[:3])
            if name.endswith(".py") and (shared or mine):
                with open(os.path.join(ROOT, folder, name), "rb") as f:
                    h.update(f.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def git_commit():
    """The commit the repository is at, read without needing Git in the container."""
    folder = os.path.join(ROOT, ".git")
    try:
        with open(os.path.join(folder, "HEAD"), encoding="utf8") as f:
            head = f.read().strip()
        if not head.startswith("ref: "):
            return head
        name = head[5:]
        if os.path.exists(os.path.join(folder, name)):
            with open(os.path.join(folder, name), encoding="utf8") as f:
                return f.read().strip()
        with open(os.path.join(folder, "packed-refs"), encoding="utf8") as f:
            return next((x.split()[0] for x in f if x.strip().endswith(name)), None)
    except OSError:
        return None


def one_by_one(run, jobs):
    """Do independent jobs. One that fails does not stop the next ones; the error is raised at the end."""
    failed = []
    for name, job in jobs:
        try:
            job()
        except Exception:
            print(traceback.format_exc())
            say(f"{name} FAILED, going on with the next one")
            failed.append(name)
            run.store = None                                # go on with a new connection
            run.connect()
    if failed:
        raise RuntimeError(f"failed: {', '.join(failed)}")


def say(text=""):
    print(f"[{time.strftime('%H:%M:%S')}] {text}" if text else "", flush=True)


def environment(run):
    """Facts about the machine, saved with the results."""
    cpu = memory = ""
    with open("/proc/cpuinfo") as f:
        for line in f:
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    with open("/proc/meminfo") as f:
        memory = f.readline().split(":", 1)[1].strip()
    info = run.store.admin.one("INFO", "server").decode()
    server = dict(x.split(":", 1) for x in info.splitlines() if ":" in x)
    return {"cpu": cpu, "logical_cpus": os.cpu_count(), "memory": memory, "kernel": platform.release(),
            "python": sys.version.split()[0], "redis": server["redis_version"], "redis_build": server.get("redis_build_id"),
            "packages": {p: version(p) for p in ("numpy", "scipy", "redis", "hiredis", "spacy", "matplotlib")},
            "settings": run.s, "settings_hash": run.settings_hash, "code_hash": run.code_hash, "git_commit": run.commit,
            "started": time.strftime("%Y-%m-%d %H:%M:%S %z")}


@dataclass
class Variant:
    """One method with one set of search settings, ready to be timed."""
    label: str
    layout: object
    logins: list
    ef: int = 50
    filter_ef: int = None
    small: int = 0                    # keys with at most this many documents are searched in the main thread
    snapshot: bool = False            # all keys searched in one MULTI/EXEC, so that they show one moment in time
    sessions: dict = field(default_factory=dict)

    def commands(self, role, query, k):
        lay = self.layout
        flt = role_filter(role) if lay.needs_filter[role] else None
        return [vsim(key, query, k, ef_for(lay, key, self.ef, k), flt, self.filter_ef if flt else None,
                     len(lay.docs[key]) <= self.small) for key in lay.routes[role]]

    def search(self, store, role, query, k):
        session = self.sessions.get(role)
        if session is None:
            session = self.sessions[role] = store.session(self.logins[role])
        start = time.perf_counter()
        commands = self.commands(role, query, k)
        if self.snapshot:
            replies = session.call(["MULTI"], *commands, ["EXEC"])[-1]
        else:
            replies = session.call(*commands)
        found = merge(replies, k)
        return (time.perf_counter() - start) * 1000, found

    def copy(self, **changes):
        new = Variant(self.label, self.layout, self.logins, self.ef, self.filter_ef, self.small, self.snapshot)
        for name, value in changes.items():
            setattr(new, name, value)
        return new

    def close(self):
        for s in self.sessions.values():
            s.close()
        self.sessions = {}


class Cell:
    """One policy with several methods loaded side by side, so they can be timed in turns."""

    def __init__(self, run, kind, n_docs, seed, shares=None, role_weight=None, n_roles=100):
        self.run, self.s, self.store = run, run.s, run.connect()
        self.policy = make_policy(kind, n_docs, n_roles, run.s["shares"] if shares is None else shares, seed)
        self.vectors, self.n_docs = run.vectors[:n_docs], n_docs
        if len(self.vectors) < n_docs:
            raise SystemExit(f"only {len(self.vectors)} documents available, {n_docs} asked")
        self.allowed = self.policy.allowed()
        self.rng = np.random.default_rng([7, seed])
        n_roles = self.policy.n_roles
        self.role_weight = np.full(n_roles, 1 / n_roles) if role_weight is None else role_weight
        tune, test = run.s["tuning_queries"], run.s["test_queries"]
        pick = self.rng.permutation(len(run.questions))[:tune + test]      # tuning and test never share a query
        roles = self.rng.choice(n_roles, tune + test, p=self.role_weight)
        self.k = run.s["k"]
        self.tuning = self._questions(pick[:tune], roles[:tune])
        self.test = self._questions(pick[tune:], roles[tune:])
        self.variants, self.stats = {}, {}
        self.store.clear()

    def _questions(self, pick, roles):
        queries = self.run.questions[pick]
        return Truth(self.vectors, queries, roles, self.allowed, self.k), [q.tobytes() for q in queries], roles

    def add(self, layout, label=None):
        """Load a method, create its role logins and tune its search settings."""
        label = label or layout.name
        seconds, memory = self.store.load(layout, self.vectors, self.policy.masks, workers=self.s["load_workers"])
        variant = Variant(label, layout, self.store.grant(layout, ("multi", "exec")))
        self.tune(variant)
        fan = float(np.average([len(r) for r in layout.routes], weights=self.role_weight))
        self.variants[label] = variant
        self.stats[label] = {"copies": layout.copies(self.n_docs), "memory_mb": memory / 1e6, "load_s": seconds,
                             "plan_s": layout.seconds, "keys": len(layout.docs), "keys_per_search": fan,
                             "rules_per_role": float(np.mean([len(o) for o in layout.opens])),
                             "roles_needing_filter": int(sum(layout.needs_filter)), "ef": variant.ef,
                             "filter_ef": variant.filter_ef, "tuned_recall": self.tuned_recall, **layout.info}
        say(f"  {label:14s} copies {layout.copies(self.n_docs):5.2f}  memory {memory / 1e6:6.0f} MB  loaded in {seconds:5.0f} s"
            f"  keys per search {fan:5.1f}  EF {variant.ef}  FILTER-EF {variant.filter_ef}  recall {self.tuned_recall:.3f}"
            + ("" if layout.info.get("reached_budget", True) else "  (storage budget NOT reached)"))
        return variant

    def snapshot_of(self, label):
        """The same method again, but with all keys of a search read in one transaction."""
        new = f"{label}_snapshot"
        self.variants[new] = self.variants[label].copy(label=new, snapshot=True)
        self.stats[new] = self.stats[label]

    def _try(self, variant, ef, filter_ef):
        truth, queries, roles = self.tuning
        trial = variant.copy(ef=ef, filter_ef=filter_ef)
        trial.sessions = variant.sessions
        ms, recall = [], []
        for i, (q, r) in enumerate(zip(queries, roles)):
            t, found = trial.search(self.store, int(r), q, self.k)
            ms.append(t)
            recall.append(truth.recall(i, found))
        return float(np.mean(ms)), float(np.mean(recall))

    def tune(self, variant):
        """Find the fastest search settings that reach the target recall on the tuning queries."""
        target, good, seen = self.s["tuning_recall"], [], []
        filters = any(variant.layout.needs_filter)
        for ef in EF_GRID:
            reached = False
            for filter_ef in (FILTER_EF_GRID if filters else [None]):
                ms, recall = self._try(variant, ef, filter_ef)
                seen.append((recall, -ms, ef, filter_ef))
                if recall >= target:
                    good.append((ms, ef, filter_ef))
                    reached = True
                    break
                if good and ms > min(good)[0]:              # already slower than the best and not accurate enough
                    break
            if reached and (not filters or len(good) >= 3 or ms > 1.2 * min(good)[0]):
                break
        if good:                                            # second pass over the three fastest settings
            best = min((self._try(variant, ef, fe)[0] + ms, ef, fe) for ms, ef, fe in sorted(good)[:3])
            variant.ef, variant.filter_ef = best[1], best[2]
        else:
            variant.ef, variant.filter_ef = max(seen)[2:]
        self.tuned_recall = self._try(variant, variant.ef, variant.filter_ef)[1]

    def one_client(self, variants, block=25):
        """Time the test queries for every variant in turns: 25 queries each, in a new random order
        every round, so that a slow moment of the computer hits all methods."""
        truth, queries, roles = self.test
        _, warm, warm_roles = self.tuning
        for v in variants:
            for q, r in zip(warm[:100], warm_roles[:100]):
                v.search(self.store, int(r), q, self.k)
        n = len(queries)
        ms = {v.label: np.zeros(n) for v in variants}
        recall = {v.label: np.zeros(n) for v in variants}
        leaks = {v.label: 0 for v in variants}
        for start in range(0, n, block):
            for j in self.rng.permutation(len(variants)):
                v = variants[j]
                for i in range(start, min(start + block, n)):
                    ms[v.label][i], found = v.search(self.store, int(roles[i]), queries[i], self.k)
                    recall[v.label][i] = truth.recall(i, found)
                    leaks[v.label] += truth.forbidden(i, found)
        out = {}
        for v in variants:
            cpu = self.store.cpu()
            for i in range(min(200, n)):
                v.search(self.store, int(roles[i]), queries[i], self.k)
            out[v.label] = {**summary(ms[v.label]), "recall": float(recall[v.label].mean()), "forbidden": leaks[v.label],
                            "redis_cpu_ms": (self.store.cpu() - cpu) * 1000 / min(200, n)}
        return out, {**ms, **{f"{name}|recall": r.astype(np.float32) for name, r in recall.items()}}

    def effort_curve(self, factors=(0.5, 1, 2, 4, 8), count=500, block=100):
        """Accuracy against time: every method again with its tuned search effort made smaller and larger, in
        blocks of searches in random order."""
        truth, queries, roles = self.test
        count, trials, got = min(count, len(queries)), {}, {}
        for label, v in self.variants.items():
            for f in factors if not v.snapshot else ():
                t = trials[label, f] = v.copy(ef=max(self.k, round(v.ef * f)),
                                              filter_ef=v.filter_ef and max(self.k, round(v.filter_ef * f)))
                t.sessions = v.sessions
        blocks = [(key, start) for key in trials for start in range(0, count, block)]
        for j in self.rng.permutation(len(blocks)):
            key, start = blocks[j]
            for i in range(start, min(start + block, count)):
                ms, found = trials[key].search(self.store, int(roles[i]), queries[i], self.k)
                got.setdefault(key, []).append((ms, truth.recall(i, found)))
        return [{"label": label, "factor": f, "ef": t.ef, "filter_ef": t.filter_ef,
                 "recall": float(np.mean([r for _, r in got[label, f]])), **summary([ms for ms, _ in got[label, f]])}
                for (label, f), t in trials.items()]

    def equal_effort(self, labels, totals=(20, 50, 100)):
        """Recall on the test queries when all methods spend the same total EF per search. A method that searches
        several keys shares it out. When less than k is left for a key, fewer than k documents are asked from
        that key, because Redis never uses an EF below COUNT."""
        truth, queries, roles = self.test
        out = []
        for total in totals:
            for label in labels:
                v, recall, spent = self.variants[label], [], []
                for i, (q, r) in enumerate(zip(queries, map(int, roles))):
                    keys = v.layout.routes[r]
                    ef = max(1, round(total / max(len(keys), 1)))
                    if r not in v.sessions:
                        v.sessions[r] = self.store.session(v.logins[r])
                    replies = v.sessions[r].call(*[vsim(key, q, min(self.k, ef), ef) for key in keys])
                    spent.append(ef * len(keys))
                    recall.append(truth.recall(i, merge(replies, self.k)))
                out.append({"label": label, "total_ef": total, "spent_ef": float(np.mean(spent)), "recall": float(np.mean(recall)),
                            "recall_sd": float(np.std(recall, ddof=1)), "searches": len(recall)})
        return out

    def _window(self, variant, clients, seconds, turn, steps=None, share=0.0):
        """One time window in which all clients work without pause. With `steps`, a share of what they do is
        a permission change. Returns the times of all searches and of all changes."""
        _, queries, roles = self.test
        variant.close()                                     # connections cannot be shared between processes
        gate = fork.Barrier(clients, timeout=300)           # an error in one client must not stop the others for ever

        def client(number):
            mine, rng = variant.copy(), np.random.default_rng([number, 99, turn])      # another order in every window
            mine.sessions = {int(r): self.store.session(variant.logins[r]) for r in np.unique(roles)}
            order = rng.permutation(len(queries))
            for i in order[:30]:
                mine.search(self.store, int(roles[i]), queries[i], self.k)
            admin = Session(self.store.address, ADMIN, self.store.password) if steps else None
            searches, changes, at = [], [], 0
            gate.wait()
            end = time.perf_counter() + seconds
            while time.perf_counter() < end:
                if steps and rng.random() < share:
                    todo = steps[number][len(changes) % len(steps[number])]
                    start = time.perf_counter()
                    change(admin, todo)
                    changes.append((time.perf_counter() - start) * 1000)
                else:
                    i = order[at % len(order)]
                    searches.append(mine.search(self.store, int(roles[i]), queries[i], self.k)[0])
                    at += 1
            if len(changes) % 2:                            # give back what was taken away last
                change(admin, steps[number][len(changes) % len(steps[number])])
            return searches, changes
        parts = run_parallel(client, range(clients), results=True)
        return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])

    def many_clients(self, variants, counts, share=0.0):
        """Searches per second and times with several clients at once. Every method gets several short
        windows, in a new random order every round, and its times are pooled."""
        seconds, rounds, pool = self.s["client_seconds"], self.s["client_rounds"], {}
        for turn in range(rounds):
            for clients in counts:
                for j in self.rng.permutation(len(variants)):
                    v = variants[j]
                    steps = [self._steps(v.layout, number, clients) for number in range(clients)] if share else None
                    pool.setdefault((v.label, clients), []).append(self._window(v, clients, seconds, turn, steps, share))
        def lasted(part, clients):
            """Seconds a window really took: the last search of a client may end after the planned time."""
            return max(seconds, (part[0].sum() + part[1].sum()) / 1000 / clients)
        out = {}
        for (label, clients), parts in pool.items():
            searches, changes = (np.concatenate([p[i] for p in parts]) for i in (0, 1))
            time_used = sum(lasted(p, clients) for p in parts)
            out[label, clients] = {**summary(searches), "clients": clients, "qps": len(searches) / time_used,
                                   "qps_per_window": [len(p[0]) / lasted(p, clients) for p in parts],
                                   "p95_per_window": [float(np.percentile(p[0], 95)) if len(p[0]) else None for p in parts],
                                   "percentiles_1_to_99": [round(float(x), 4) for x in np.percentile(searches, range(1, 100))]}
            if share:
                some = len(changes) > 0                     # a very slow method may not get to a change at all
                out[label, clients].update(changes_per_s=len(changes) / time_used,
                                           change_p50_ms=float(np.median(changes)) if some else None,
                                           change_p95_ms=float(np.percentile(changes, 95)) if some else None)
        return out

    def _other_rights(self, old, rng):
        """A random permission change: one role loses or gets the document."""
        have = bits(old)
        free = [r for r in range(self.policy.n_roles) if not old >> r & 1]
        lose = not free or (len(have) > 1 and rng.random() < 0.5)
        return old ^ 1 << int(rng.choice(have if lose else free))

    def _steps(self, layout, number, clients, count=40):
        """Commands for one client: change a document, change it back, go on with the next one. Two clients
        never change the same document."""
        rng, steps = np.random.default_rng([number, 98]), []
        for d in rng.choice(np.arange(number, self.n_docs, clients), count, replace=False):
            d, old = int(d), self.policy.masks[int(d)]
            new, vector = self._other_rights(old, rng), self.vectors[d].tobytes()
            steps += [change_commands(layout, d, vector, old, new), change_commands(layout, d, vector, new, old)]
        return steps

    def write_cost(self, variant, count, class_weight=None):
        """Time permission changes, half of them a role that gets a document and half a role that loses it,
        and undo each one. Counts the Redis commands, and the access rules an administrator must add because
        a role that may read the document cannot open any of its keys."""
        rng, lay, masks = np.random.default_rng(5), variant.layout, self.policy.masks
        everyone = (1 << self.policy.n_roles) - 1
        out, ms = {}, {}
        for kind in ("grant", "remove"):
            fits = (lambda m: m != everyone) if kind == "grant" else (lambda m: m.bit_count() > 1)
            if class_weight is None:
                docs = rng.choice([d for d in range(self.n_docs) if fits(masks[d])], count // 2, replace=False)
            else:                                           # documents whose permissions change often come up often
                groups = [m for m in class_weight if fits(m)]
                p = np.array([class_weight[m] for m in groups])
                docs = [int(rng.choice(self.policy.classes()[groups[h]])) for h in rng.choice(len(groups), count // 2, p=p / p.sum())]
            times, commands, rules = [], [], []
            for d in map(int, docs):
                old, vector = masks[d], self.vectors[d].tobytes()
                have = set(bits(old))
                choice = [r for r in range(self.policy.n_roles) if r not in have] if kind == "grant" else sorted(have)
                new = old ^ 1 << int(rng.choice(choice))
                todo, keys = change_commands(lay, d, vector, old, new), set(lay.place(new))
                start = time.perf_counter()
                change(self.store.admin, todo)
                times.append((time.perf_counter() - start) * 1000)
                commands.append(len(todo))
                rules.append(sum(not keys & set(lay.opens[r]) for r in bits(new)))
                change(self.store.admin, change_commands(lay, d, vector, new, old))
            ms[kind] = np.array(times)
            out.update({f"commands_{kind}": float(np.mean(commands)), f"{kind}_p50_ms": float(np.median(times)),
                        f"access_rules_{kind}": float(np.mean(rules))})
        return out, ms


def table(rows, columns, title=""):
    """Print a plain text table."""
    if title:
        say(title)
    cells = [[c for c, _ in columns]] + [[_fmt(r.get(key)) for _, key in columns] for r in rows]
    widths = [max(len(row[i]) for row in cells) for i in range(len(columns))]
    for n, row in enumerate(cells):
        print("  " + "  ".join(c.ljust(w) if i == 0 else c.rjust(w) for i, (c, w) in enumerate(zip(row, widths))))
        if n == 0:
            print("  " + "  ".join("-" * w for w in widths))
    print(flush=True)


def _fmt(v):
    if isinstance(v, float):
        return f"{v:.3f}" if abs(v) < 10 else f"{v:,.1f}"
    return "-" if v is None else str(v)
