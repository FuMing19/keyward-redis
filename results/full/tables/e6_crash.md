**Server killed during permission changes**

| permission change | crashes | acknowledged changes | wrong documents | crashes with a change of several commands in flight | half-finished | found old | found new | restart (s) | change p50, written to disk first (ms) |
|---|---|---|---|---|---|---|---|---|---|
| one transaction | 20 | 4696 | 0 | 18 | 0 | 4 | 16 | 0.57 | 2.54 |
| step by step, removing first | 20 | 1039 | 0 | 20 | 16 | 2 | 2 | 0.19 | 11.03 |
