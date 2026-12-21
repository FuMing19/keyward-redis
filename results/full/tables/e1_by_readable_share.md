**Search time by the share of documents the role may read**

| policy | role may read | searches | method | p50 (ms) | p95 (ms) |
|---|---|---|---|---|---|
| erbac | 0-2% | 525 | Shared index + filter | 6.73 | 12.27 |
| erbac | 0-2% | 525 | One index per role | 0.41 | 0.56 |
| erbac | 0-2% | 525 | HoneyBee* | 1.67 | 2.70 |
| erbac | 0-2% | 525 | SIEVE* | 0.39 | 0.52 |
| erbac | 0-2% | 525 | KeyWard 1.1 | 0.61 | 1.01 |
| erbac | 0-2% | 525 | KeyWard 1.5 | 0.50 | 0.75 |
| erbac | 0-2% | 525 | KeyWard 1.5, snapshot | 0.28 | 0.41 |
| erbac | 2-5% | 1154 | Shared index + filter | 5.12 | 8.27 |
| erbac | 2-5% | 1154 | One index per role | 0.49 | 0.62 |
| erbac | 2-5% | 1154 | HoneyBee* | 1.83 | 3.67 |
| erbac | 2-5% | 1154 | SIEVE* | 0.55 | 4.12 |
| erbac | 2-5% | 1154 | KeyWard 1.1 | 3.04 | 4.84 |
| erbac | 2-5% | 1154 | KeyWard 1.5 | 0.62 | 1.05 |
| erbac | 2-5% | 1154 | KeyWard 1.5, snapshot | 0.35 | 0.59 |
| erbac | 5-10% | 2034 | Shared index + filter | 3.46 | 5.78 |
| erbac | 5-10% | 2034 | One index per role | 0.53 | 0.66 |
| erbac | 5-10% | 2034 | HoneyBee* | 3.01 | 4.14 |
| erbac | 5-10% | 2034 | SIEVE* | 3.23 | 4.50 |
| erbac | 5-10% | 2034 | KeyWard 1.1 | 5.37 | 8.26 |
| erbac | 5-10% | 2034 | KeyWard 1.5 | 1.00 | 1.96 |
| erbac | 5-10% | 2034 | KeyWard 1.5, snapshot | 0.58 | 0.99 |
| erbac | 10-100% | 1287 | Shared index + filter | 2.41 | 3.90 |
| erbac | 10-100% | 1287 | One index per role | 0.56 | 0.69 |
| erbac | 10-100% | 1287 | HoneyBee* | 2.81 | 3.97 |
| erbac | 10-100% | 1287 | SIEVE* | 3.12 | 4.37 |
| erbac | 10-100% | 1287 | KeyWard 1.1 | 9.19 | 12.53 |
| erbac | 10-100% | 1287 | KeyWard 1.5 | 1.78 | 3.12 |
| erbac | 10-100% | 1287 | KeyWard 1.5, snapshot | 0.91 | 1.49 |
| tree | 0-2% | 46 | Shared index + filter | 3.98 | 5.30 |
| tree | 0-2% | 46 | One index per role | 0.39 | 0.51 |
| tree | 0-2% | 46 | HoneyBee* | 1.90 | 2.71 |
| tree | 0-2% | 46 | SIEVE* | 0.38 | 0.44 |
| tree | 0-2% | 46 | One index per class | 9.48 | 11.47 |
| tree | 0-2% | 46 | KeyWard 1.1 | 0.57 | 0.79 |
| tree | 0-2% | 46 | KeyWard 1.5 | 0.36 | 0.52 |
| tree | 0-2% | 46 | KeyWard 1.5, snapshot | 0.21 | 0.28 |
| tree | 2-5% | 4189 | Shared index + filter | 3.68 | 5.17 |
| tree | 2-5% | 4189 | One index per role | 0.45 | 0.57 |
| tree | 2-5% | 4189 | HoneyBee* | 1.44 | 2.03 |
| tree | 2-5% | 4189 | SIEVE* | 3.17 | 4.86 |
| tree | 2-5% | 4189 | One index per class | 26.39 | 29.70 |
| tree | 2-5% | 4189 | KeyWard 1.1 | 0.93 | 1.20 |
| tree | 2-5% | 4189 | KeyWard 1.5 | 0.57 | 0.77 |
| tree | 2-5% | 4189 | KeyWard 1.5, snapshot | 0.33 | 0.46 |
| tree | 5-10% | 765 | Shared index + filter | 3.25 | 4.79 |
| tree | 5-10% | 765 | One index per role | 0.48 | 0.61 |
| tree | 5-10% | 765 | HoneyBee* | 1.58 | 2.08 |
| tree | 5-10% | 765 | SIEVE* | 3.25 | 4.78 |
| tree | 5-10% | 765 | One index per class | 31.91 | 34.84 |
| tree | 5-10% | 765 | KeyWard 1.1 | 1.09 | 1.42 |
| tree | 5-10% | 765 | KeyWard 1.5 | 0.78 | 1.01 |
| tree | 5-10% | 765 | KeyWard 1.5, snapshot | 0.46 | 0.59 |
