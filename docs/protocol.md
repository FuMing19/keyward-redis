# Protocol: what is tested and when it counts as a success

Written on 21 December 2026, before the first full run. The commit that holds this file is pushed to GitHub and tagged
`before-final-runs` first. Every raw result stores the commit, the settings number and the code number it was made with.
After the first full run no objective is reworded and no setting is changed. An objective that fails is reported as "not met".

**Words used here.** *recall@10*: the share of the 10 exactly best documents that a search returned. *EF*: how many
candidates Redis keeps while it searches; a larger EF finds more and takes longer. *95th percentile*: 95 of 100 searches
are faster than this. *Copies*: how often a document is stored, on average. *HoneyBee\**, *SIEVE\**: our own versions of
these two published methods (see `reused-vs-new.md`).

## Objectives

They are checked by `experiments/report.py`: O2, O3 and O4 as means over the five seeds of E1 (over the finished ones if the
run cannot be completed; the number is printed), O1 and O5 as sums over all seeds. `quick` prints them too, but only
`full` counts.
"Threads" means that Redis searches every key in a thread of its own, its normal way of working. E1, E3 and E4 also time
every method with keys of up to 2,000 documents searched in the main thread. That is reported beside it and does not
count for the objectives. The snapshot search (all keys read in one transaction) always runs in the main thread, because
Redis starts no threads inside a transaction; it does not count for O2 either.

| | Objective | Where |
|---|---|---|
| O1 Security | With Redis's default user switched off, KeyWard returns 0 forbidden documents and accepts 0 other commands in every misuse test, also after the crash test. An answer that is neither a result nor a refusal counts as a failure. The control (same layout without key rules) must leak, otherwise the test itself is broken | E5, E6b |
| O2 Speed | KeyWard with a budget of 1.5 copies has a 95th percentile search time of at most half that of the shared filtered index, and not above that of HoneyBee* with the same budget. Tree and ERBAC policy, 120,000 documents, 1 and 8 clients, threads | E1 |
| O3 Memory | In the same runs it uses at most 1.5 times the Redis memory of the shared index, and not more than HoneyBee* | E1 |
| O4 Accuracy | recall@10 is at least 0.95 for every method after tuning; and with the same total search effort (an EF of 100 per search, shared out over the keys), KeyWard 1.5 is within 0.01 of one index per role. 20 and 50 are shown beside it | E1 |
| O5 Integrity | With one transaction per permission change: after a change is acknowledged, 0 later searches return the document to the role that lost it (the control with a deliberate fault must show some). After a crash every document is in its right keys, and the change in flight is fully old or fully new. The same test with step-by-step changes must leave some half-finished, otherwise it proves nothing | E6a, E6b |

Three checks of our HoneyBee version and its generators (E0): it gives the same partitions as `hand-worked-case.md`; one
index per role stores within 15% of the 3.5 copies per document that the paper reports for the tree policy, measured
without our 5% extra shares (the other two policies are printed beside the paper's numbers); and on the tree policy
HoneyBee* is faster than the shared filtered index, as its paper reports (95th percentile, one client, threads, read from
E1).

## Rules of the comparison

- Same Redis, same index settings (M 16, EF 200 while building, full-precision vectors), same documents, same searches.
- Every method is tuned on the same 200 searches, which are not part of the test: the fastest settings with recall@10 of
  at least 0.96 (a little above the 0.95 that counts, because the 1,000 test searches are different ones).
- One client: all methods take turns, 25 searches each, in a new random order every round. Several clients: six windows
  of one second per method, again in random order.
- Search effort is tuned in steps of 1.4 times for the filter, so that no method is slowed by a coarse step.
- Statistical test for E1 only: Wilcoxon signed-rank test on the same searches under two methods, with Holm's correction,
  and the ratio of the medians with a 95% interval from drawing whole roles.
- Three seeds for every experiment. Seeds 4 and 5 for E1 follow at the end. The crash test and the disk test use one
  seed, and the crash test makes 20 crashes for each way of changing permissions.
- The laptop is plugged in, does not sleep, and has no other programs open during the run.
- A role's login gets the right to run VSIM on its own keys, and MULTI and EXEC, which the snapshot search needs. Redis
  lets every login run RESET, AUTH and HELLO as well; that is why the default user has to be switched off.
- One login is one role. A user with several roles would open the keys of all of them and search more keys.

## Expected weak points, tested on purpose

Random permissions (E4), many small keys on the ERBAC policy with a small budget (E1), and the extra commands of a
permission change (E1, E6a, E7).

## What changed since the plan of 20 December, before any full run

The pilot and the small trials named here ran on another computer, before this repository existed. They only helped to
choose the settings. Their raw files are not kept here, and none of their numbers is a result of the report.

| Plan | Now | Why |
|---|---|---|
| Tree policy: 3 or 4 children per role, drawn at random | Always 4 | The paper gives 3 to 4. With 4, one index per role stores 3.9 copies per document, closest to the paper's 3.5; drawn at random it was 4.2, outside the pass mark of 15% |
| ERBAC and random permissions as in the pilot | Made again after a second reading of the paper: with ERBAC a document can belong to several functional roles; with random permissions every role reads a random share of up to 5% | One index per role now stores about 7.0 and 2.8 copies per document (paper: 7.0 and 3.8). In the pilot it was 5.4 and 5.0 |
| The container is killed with `docker kill` | A private Redis process of the same program is killed with SIGKILL inside the test container | It can be repeated 20 times without stopping the other experiments. Both end Redis without a warning. Neither is a power cut |
| The planner counts a permission change as one write per copy | It counts the commands a change really needs: 1 when a role gets a document, as many as the key has roles when a role loses it | The old count was wrong: it rewarded shared keys, which make a change more expensive |
| Step-by-step changes as one comparison | Two: removing first, and adding first | The order decides whether a document is missed or doubled for a moment |
| "Equal search effort" | The same total EF per search, shared out over the keys, judged at 100 | With the same EF per key, KeyWard would be allowed more work. The level was chosen after small trials: at 50, KeyWard found 0.975 of the best 10 on ERBAC against 1.000 with one index per role, so the objective would fail there. All levels are reported |
| Snapshot search only in the change test | Also timed in E1 | It is the safest way to search while permissions change, so its price has to be known |
| Ablation with a budget of 1.5 copies | 1.5 and 2.5 | The weights of the searches matter only when there is room for more copies |
| Memory limit against HoneyBee* as a part of O2 | A part of O3 | It is about memory |
| O1 and O5 without controls | Each has a control that must fail, O1 also counts accepted commands | A test that cannot fail proves nothing |
| Tuned to recall@10 of 0.95 | Tuned to 0.96 | See the rules above |
| One index per access class in every experiment | Only in E1 on the tree policy, E5, the disk test of E6, and E8 | On the other policies one search would visit over a thousand keys. The tables show the number |
| Disk space in E1 at 120,000 documents | In E6 at 10,000 documents | It needs a private server for every method, and it grows in step with the number of copies |
| Mixed searches and changes only if time is left (E7) | Part of E1 | It is cheap and shows the cost of KeyWard's extra commands |
| Python 3.12, raw results as CSV | Python 3.13, raw results as JSON and NPZ, tables as CSV | Newer stable version; the raw files hold lists and arrays |

## Announced now, done after the first full run if there is time

Each extra gets its own script and its own settings file, so that nothing of the first run changes.

- The search module that comes with Redis (tag filter with an HNSW index) as one more compared method. It needs a second
  Redis server. The shared index and KeyWard 1.5 are timed again in turns with it, with the same searches and tuning.
- More and fewer roles, and more shared documents (E4b of the plan).

Left out of the plan's extras: SIEVE's own code, which needs a changed version of the FAISS library, and roles that search
unevenly as an experiment of its own, because E8 has them.

## Limits that are known before the run

No role may read more than about 5% of the documents on the tree policy, 17% on ERBAC and 6% on random permissions. A
filter is slowest when few documents pass it, so roles with wide rights would look better for the filter methods.
