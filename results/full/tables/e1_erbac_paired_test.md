**erbac policy: median time of each method divided by that of KeyWard 1.5, the same queries under both (5 seed(s), 1,000 queries each); a ratio above 1 and a positive effect mean KeyWard 1.5 is faster, below 1 and negative that it is slower; 95% interval from resampling whole roles**

| method | pairs | ratio of medians | 95% low | 95% high | rank-biserial effect | seeds where KeyWard is faster | p (Wilcoxon, Holm) |
|---|---|---|---|---|---|---|---|
| Shared index + filter | 5000 | 3.84 | 3.51 | 4.21 | 0.96 | 5 of 5 | < 0.001 |
| One index per role | 5000 | 0.55 | 0.52 | 0.58 | -0.97 | 0 of 5 | < 0.001 |
| HoneyBee* | 5000 | 2.72 | 2.58 | 2.87 | 0.96 | 5 of 5 | < 0.001 |
| SIEVE* | 5000 | 3.16 | 2.99 | 3.33 | 0.85 | 5 of 5 | < 0.001 |
| KeyWard 1.1 | 5000 | 5.49 | 5.20 | 5.77 | 1.00 | 5 of 5 | < 0.001 |
| KeyWard 1.5, snapshot | 5000 | 0.59 | 0.58 | 0.59 | -1.00 | 0 of 5 | < 0.001 |
