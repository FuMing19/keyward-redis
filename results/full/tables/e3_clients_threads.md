**Searches per second with more clients, tree policy, 120,000 documents, a thread for every key search; measured in 6 rounds, each with one window of 1 s per method and number of clients (the methods in a new random order in every round); mean ± SD over 5 seed(s)**

| method | clients | searches/s |
|---|---|---|
| Shared index + filter | 1 | 287 ± 5 |
| Shared index + filter | 4 | 1073 ± 15 |
| Shared index + filter | 8 | 1641 ± 5 |
| Shared index + filter | 16 | 2057 ± 32 |
| Shared index + filter | 32 | 1993 ± 11 |
| HoneyBee* | 1 | 724 ± 34 |
| HoneyBee* | 4 | 2544 ± 123 |
| HoneyBee* | 8 | 3749 ± 222 |
| HoneyBee* | 16 | 4407 ± 237 |
| HoneyBee* | 32 | 4392 ± 263 |
| SIEVE* | 1 | 362 ± 34 |
| SIEVE* | 4 | 1321 ± 116 |
| SIEVE* | 8 | 1992 ± 173 |
| SIEVE* | 16 | 2475 ± 203 |
| SIEVE* | 32 | 2437 ± 215 |
| KeyWard 1.1 | 1 | 1052 ± 9 |
| KeyWard 1.1 | 4 | 2541 ± 24 |
| KeyWard 1.1 | 8 | 2546 ± 39 |
| KeyWard 1.1 | 16 | 2404 ± 32 |
| KeyWard 1.1 | 32 | 2486 ± 22 |
| KeyWard 1.5 | 1 | 1721 ± 82 |
| KeyWard 1.5 | 4 | 4606 ± 177 |
| KeyWard 1.5 | 8 | 5292 ± 141 |
| KeyWard 1.5 | 16 | 4826 ± 197 |
| KeyWard 1.5 | 32 | 4836 ± 218 |
| One index per role | 1 | 2368 ± 13 |
| One index per role | 4 | 7735 ± 89 |
| One index per role | 8 | 9702 ± 122 |
| One index per role | 16 | 8987 ± 198 |
| One index per role | 32 | 8521 ± 86 |
