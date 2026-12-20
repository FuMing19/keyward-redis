# KeyWard: engine-enforced access control for vector search in Redis

Final assessment project for SEG2102 Database Management Systems, Sunway College, September 2026.
Group 96: Heng Fu Ming and Teh Yao Xuan.

A company wants its staff to search documents by meaning, but a role must never receive a document it may
not read. The usual way is one shared index and a permission filter in every search. If the application forgets the
filter, or a user manages to change it, forbidden documents come back. KeyWard stores the documents so that **every
Redis key holds only documents that every role with access to that key may read**. Redis's own access rules then do
the protecting, and no filter is needed. A planner decides which documents are copied, aiming at a storage budget.

The repository holds the complete code and the settings. The raw results, the tables and figures made from them, the
logs and the screenshots are added after the runs.

## Run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and Git. Nothing else is installed on
your computer. The first build downloads about 400 MB. Docker needs at least 8 GB of memory for the full run.

```
git clone https://github.com/FuMing19/keyward-redis.git
cd keyward-redis
docker compose build
docker compose run --rm bench tests
docker compose run --rm bench quick
docker compose run --rm bench full
```

Docker Compose starts Redis 8.12.2 and a container with Python 3.13, and the code creates all logins and data itself.
Once our own results are in the repository (`results/full`), finished parts are skipped. To make your own, first rename the
folder: `ren results our-results` on Windows, `mv results our-results` elsewhere. Do not edit files while a run is going.

`full` starts only in a folder with a Git commit, because every raw result stores the commit it was made with.

| Command | What it does | Time |
|---|---|---|
| `tests` | Checks the placement rules, the logins, the permission changes and the repair. Every line must say PASSED | about 1 minute |
| `quick` | A small version of every experiment, to check that all of it works on your computer | about 10 minutes |
| `full` | The runs behind the report. If it stops, start the same command again: finished parts are skipped | about 4 to 7 hours |
| `full e6` | One experiment of the full run (after E0, which all others need) | |
| `report full` | Makes the tables and figures again from the saved results | about 1 minute |
| `show e5` | Prints the log of one experiment (e0 to e6, and e8; E7 is part of e1) | a moment |

`docker compose down --remove-orphans` stops everything, also a run that goes on in the background. With `-v` it also
deletes the cached vectors. Start only one command at a time: a second run
refuses to start, because both would use the same database.

## What to expect

`tests` ends with `31 passed`. `quick` and `full` print a table after every experiment and end with the objectives,
which were fixed before the first full run. The conditions are in [docs/protocol.md](docs/protocol.md).

| | Objective, short form |
|---|---|
| O1 | With Redis's default user switched off, KeyWard returns 0 forbidden documents in every misuse test, also after a crash |
| O2 | With a budget of 1.5 copies per document, 95 of 100 searches finish within half the time that the shared index needs, and not later than with HoneyBee* |
| O3 | Its memory is at most 1.5 times that of the shared index, and not above HoneyBee* |
| O4 | At least 95% of the 10 best documents are found by every method (recall@10), and KeyWard is within 0.01 of one index per role at equal effort |
| O5 | With one transaction per change, nothing is returned after an acknowledged removal, and every document is in place after a crash |

An objective that fails is printed as "not met". Times depend on the computer.

\* HoneyBee and SIEVE are **our own re-implementations on Redis**, not the authors' programs. See
[docs/reused-vs-new.md](docs/reused-vs-new.md).

## Experiments

| | Question | File |
|---|---|---|
| E0 | Do our HoneyBee and the permission generators behave as the paper says? What does one key search cost on this machine? | `experiments/e0_fidelity.py` |
| E1 | How do the methods compare at 120,000 documents? Seven on the tree policy, six on ERBAC, where one index per access class would visit over a thousand keys per search | `experiments/e1_main.py` |
| E2 | What does each extra copy buy? | `experiments/e2_budget.py` |
| E3 | What happens with more documents and more clients? | `experiments/e3_scale.py`, `e1_main.py` |
| E4 | What happens when permissions have no structure? (KeyWard is expected to lose) | `experiments/e4_random.py` |
| E5 | What leaks when the application makes a mistake or is attacked? | `experiments/e5_security.py` |
| E6 | Are permission changes safe while others search, and after a crash? How much disk is used? | `experiments/e6_integrity.py` |
| E7 | What happens when searches are mixed with permission changes? | `experiments/e1_main.py` |
| E8 | Which part of KeyWard matters? | `experiments/e8_ablation.py` |

**Data.** 120,000 AG News articles, downloaded by the script (not stored here), as 300-dimensional spaCy vectors. The
searches are other articles from the same source. **Permissions.** 100 roles, made by three generators after the HoneyBee
paper: a role tree, business roles made of functional roles (ERBAC), and random rights. 5% of the documents are also
shared with one or two more roles. **Method.** Every compared method gets the same index settings and is tuned to at least
the same accuracy first. Every role has its own Redis login with the right to run VSIM on its own keys, MULTI and EXEC. Redis lets every
login run RESET, AUTH and HELLO too, which is why the default user is switched off. Three random seeds (five for E1, one for the crash and disk tests), and methods timed in turns in random order. Settings: [config/full.json](config/full.json) and
[config/quick.json](config/quick.json).

A storage budget is a target, not a guarantee: the planner tries at most 300 shared keys. On ERBAC with a budget of 1.1, and
on random permissions, it stops above the budget. The tables have a column that says so.

## Where the numbers come from

```
results/full/raw/         one file per experiment and seed, with the Git commit, settings number, code number and time
results/full/tables/      made from raw/ by experiments/report.py
results/full/figures/     made from raw/ by experiments/report.py
results/full/SHA256SUMS.txt   check sums of the raw files; their common sum is printed at the end of the log
results/full/replaced/    results made with other settings or code, kept when a part runs again
evidence/logs/            one log per start of quick or full, with the time on every message
evidence/screenshots/     taken by hand on the same computer
```

## Other folders

```
src/keyward/     the method, the compared methods, the Redis code, the misuse and crash tests
experiments/     one file per experiment, and the report builder
tests/           correctness tests
config/          settings of the quick and the full run
docs/            protocol, each module in plain words, what is reused and what is new, small cases to check by hand
```

## Limits

- Redis Vector Sets are still marked as beta.
- One dataset, and permissions that are generated, not taken from a company.
- Everything runs on one computer, clients and server on the same processor. Network delay is not measured.
- The administrator who loads the data is trusted.
- One login is one role. A user with several roles would open the keys of all of them and search more keys.
- A plain search visits several keys one after the other. While permissions change, it can miss a document or get it
  twice for a moment. The snapshot search avoids that (E6).
- The crash test kills the Redis process. It is not a power cut. The speed tests run without the append-only file; the
  time of a change that is written to disk first is measured in the crash test.
