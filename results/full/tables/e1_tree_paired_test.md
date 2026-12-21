**tree policy: median time of each method divided by that of KeyWard 1.5, the same queries under both (5 seed(s), 1,000 queries each); a ratio above 1 and a positive effect mean KeyWard 1.5 is faster, below 1 and negative that it is slower; 95% interval from resampling whole roles**

| method | pairs | ratio of medians | 95% low | 95% high | rank-biserial effect | seeds where KeyWard is faster | p (Wilcoxon, Holm) |
|---|---|---|---|---|---|---|---|
| Shared index + filter | 5000 | 6.12 | 5.99 | 6.23 | 1.00 | 5 of 5 | < 0.001 |
| One index per role | 5000 | 0.76 | 0.75 | 0.77 | -0.94 | 0 of 5 | < 0.001 |
| HoneyBee* | 5000 | 2.49 | 2.44 | 2.53 | 0.98 | 5 of 5 | < 0.001 |
| SIEVE* | 5000 | 5.36 | 5.26 | 5.46 | 0.94 | 5 of 5 | < 0.001 |
| One index per class | 5000 | 45.37 | 44.82 | 45.91 | 1.00 | 5 of 5 | < 0.001 |
| KeyWard 1.1 | 5000 | 1.61 | 1.59 | 1.63 | 1.00 | 5 of 5 | < 0.001 |
| KeyWard 1.5, snapshot | 5000 | 0.58 | 0.57 | 0.58 | -1.00 | 0 of 5 | < 0.001 |
