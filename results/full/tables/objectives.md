**Objectives fixed before the final runs**

| objective | target | measured | result |
|---|---|---|---|
| E0 our HoneyBee behaves as published | faster than the shared filtered index on the tree policy | p95 2.00 ms against 5.11 ms | yes |
| E0 our tree generator | copies per document within 15% of the published 3.5 | 3.88 | yes |
| O1 security | default user off: 0 forbidden documents, accepted commands and unclear answers in every misuse test, also after a crash; the control without key rules must leak | 0 before and 0 after the crash test; control 327,820 | met |
| O2 speed, erbac, 1 client(s) | p95 at most half of shared, not above HoneyBee* | KeyWard 2.48 ms, shared 8.14 ms, HoneyBee* 3.97 ms | met |
| O2 speed, erbac, 8 client(s) | p95 at most half of shared, not above HoneyBee* | KeyWard 7.30 ms, shared 11.80 ms, HoneyBee* 5.90 ms | not met |
| O3 memory, erbac | at most 1.5 times the shared index, not above HoneyBee* | 1.46 times; HoneyBee* 1.56 times | met |
| O4 accuracy, erbac | recall@10 at least 0.95 for every method | lowest 0.962 (Shared index + filter) | met |
| O4 accuracy at equal search effort, erbac | within 0.01 of one index per role, both with a total EF of 100 | KeyWard 0.977 (EF spent 100), one index per role 0.999 (EF spent 100) | not met |
| O2 speed, tree, 1 client(s) | p95 at most half of shared, not above HoneyBee* | KeyWard 0.86 ms, shared 5.11 ms, HoneyBee* 2.00 ms | met |
| O2 speed, tree, 8 client(s) | p95 at most half of shared, not above HoneyBee* | KeyWard 2.12 ms, shared 7.24 ms, HoneyBee* 3.44 ms | met |
| O3 memory, tree | at most 1.5 times the shared index, not above HoneyBee* | 1.41 times; HoneyBee* 1.54 times | met |
| O4 accuracy, tree | recall@10 at least 0.95 for every method | lowest 0.960 (SIEVE*) | met |
| O4 accuracy at equal search effort, tree | within 0.01 of one index per role, both with a total EF of 100 | KeyWard 0.998 (EF spent 100), one index per role 1.000 (EF spent 100) | met |
| O5 integrity (one transaction per change) | nothing returned after an acknowledged removal (the control with a fault must show some); every document in place after a crash and no change half-finished (step by step must show some) | 0 of 125,135 searches, control 64,975; 0 wrong documents and 0 half-finished changes in 20 crashes, step by step 16 in 20 | met |
