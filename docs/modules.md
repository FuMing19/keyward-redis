# What each file does, in plain words

| File | What it does |
|---|---|
| `src/keyward/data.py` | Downloads the AG News articles and turns each one into 300 numbers. Articles with a close meaning get close numbers |
| `src/keyward/rbac.py` | Decides which roles may read which article. Three kinds of policy: a role tree, business roles made of functional roles, and random |
| `src/keyward/planner.py` | KeyWard's brain. Starts with one Redis key per role, then adds shared keys where that saves the most copies for the least extra time |
| `src/keyward/layouts.py` | Describes every compared method in the same way: which keys exist, what they hold, who may open them |
| `src/keyward/store.py` | Talks to Redis: logins, loading, searching, permission changes in one transaction, and the repair after a failed change |
| `src/keyward/metrics.py` | Finds the exact right answers by comparing with every readable article, and scores what Redis returned |
| `src/keyward/attacks.py` | Logs in as each role and tries to get forbidden articles in five ways |
| `src/keyward/changes.py` | Changes permissions while others search, kills the database in the middle, and measures disk space |
| `experiments/common.py` | Settings, saved results, tuning every method to at least the same accuracy, and timing methods in turns |
| `experiments/e0` to `e8` | One file per experiment. E7 is inside E1, because it uses the same loaded data |
| `experiments/run_all.py` | Starts the tests and the experiments, writes the log, and goes on when one experiment fails |
| `experiments/report.py` | Makes every table and figure from the saved results |
| `tests/` | Checks the rules on small cases: no role can reach a forbidden article, and every role finds its own |

## How one KeyWard search works

1. The application logs in to Redis as the role, for example `role_keyward_1.5_17`.
2. It asks for the 10 closest articles in each key that role may open, all in one message. With a budget of 1.5 copies
   that is about 2 keys on the tree policy and about 5 on ERBAC.
3. It merges the answers, removes an article that came twice, and keeps the best 10.

There is no permission filter in the search. If the application asks for any other key, Redis refuses.

## How one permission change works

1. Work out which keys hold the article now and which keys must hold it after the change (`place` in `planner.py`).
2. Send the additions and removals to Redis in one MULTI/EXEC transaction, so that no other command runs in between. A
   search over several keys is several commands, so it can still miss the article or get it twice for a moment. A search
   that is a transaction itself (the snapshot search) cannot.
3. Check every reply. Redis does not undo a transaction when one command fails. In that case `repair` in `store.py`
   puts the article into exactly the right keys; every step of it may safely be repeated.

## The hardest places, explained

- **The planner's waiting list** (`plan_keys`). Every possible shared key gets a score: copies saved per millisecond it
  costs. After one key is added, the scores of the others are out of date. They are checked again only when they come to
  the top: the top one is scored again, and if it is no longer the best it goes back into the list. This saves scoring
  all 300 candidates after every step. `hand-worked-case.md` does one example by hand.
- **HoneyBee's splitting** (`honeybee_partitions`). For every role that could move, two sizes are worked out at once with a
  table of role sets: how big the old partition would be without the role, and how big the new one with it.
- **SIEVE's `inside` table** (`sieve`). `inside[f, h]` is true when all documents of role f are also documents of role h,
  so that an index made for h can answer a search of f with a filter.
- **Which searches count in E6a** (`concurrent_changes`). A search counts as "after the removal" only when the removal was
  acknowledged before the search was sent and nothing was given back before the answer arrived.
- **The change in flight in E6b** (`crash_trials`). When the server is killed, one change may have been sent but not
  acknowledged. It may be found done or not done. Anything in between counts as half-finished.
- **Tuning** (`tune` in `common.py`). Search settings are tried from small to large. The first that reach the target
  recall are kept, and the three fastest are timed a second time.
- **The statistics** (`paired` in `report.py`). Two methods answer the same searches, so times are compared pair by pair
  (Wilcoxon). Holm's correction makes the test stricter because several methods are compared. The interval comes from
  drawing whole roles again and again, because searches of one role use the same keys.
