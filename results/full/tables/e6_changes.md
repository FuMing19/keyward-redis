**Permission changes while others search, 20,000 documents, tree policy, sums over 3 seed(s)**

| change, search | changes | searches after a removal | returned after removal | searches by a role that keeps access | missed | doubled | commands per change | change p50 (ms) | search p50 (ms) |
|---|---|---|---|---|---|---|---|---|---|
| KeyWard, one transaction, plain search | 16,799 | 61,047 | 0 | 126,508 | 387 | 452 | 4.5 ± 0.3 | 1.48 ± 0.12 | 1.79 ± 0.15 |
| KeyWard, one transaction, snapshot search | 15,705 | 64,088 | 0 | 132,907 | 0 | 0 | 4.5 ± 0.3 | 1.66 ± 0.01 | 1.67 ± 0.06 |
| KeyWard, step by step, removing first | 9,375 | 64,988 | 0 | 135,084 | 1,469 | 0 | 4.5 ± 0.3 | 4.65 ± 0.36 | 1.70 ± 0.14 |
| KeyWard, step by step, adding first | 9,908 | 69,645 | 0 | 145,020 | 0 | 1,497 | 4.5 ± 0.3 | 4.29 ± 0.09 | 1.59 ± 0.08 |
| KeyWard, one removal left out on purpose | 17,680 | 64,975 | 64,975 | 134,686 | 0 | 49,693 | 4.0 ± 0.3 | 1.33 ± 0.02 | 1.66 ± 0.05 |
| Shared index + filter, one command | 6,707 | 12,356 | 0 | 27,036 | 0 | 0 | 1.0 ± 0.0 | 6.73 ± 0.05 | 8.84 ± 0.04 |
