**Searches per second with more clients, tree policy, 120,000 documents, small keys searched in the main thread; measured in 6 rounds, each with one window of 1 s per method and number of clients (the methods in a new random order in every round); mean ± SD over 5 seed(s)**

| method | clients | searches/s |
|---|---|---|
| Shared index + filter | 1 | 288 ± 5 |
| Shared index + filter | 4 | 1070 ± 22 |
| Shared index + filter | 8 | 1642 ± 15 |
| Shared index + filter | 16 | 2043 ± 21 |
| Shared index + filter | 32 | 2003 ± 29 |
| HoneyBee* | 1 | 724 ± 32 |
| HoneyBee* | 4 | 2562 ± 105 |
| HoneyBee* | 8 | 3750 ± 168 |
| HoneyBee* | 16 | 4419 ± 251 |
| HoneyBee* | 32 | 4398 ± 235 |
| SIEVE* | 1 | 361 ± 35 |
| SIEVE* | 4 | 1314 ± 108 |
| SIEVE* | 8 | 1979 ± 168 |
| SIEVE* | 16 | 2505 ± 231 |
| SIEVE* | 32 | 2430 ± 211 |
| KeyWard 1.1 | 1 | 2574 ± 37 |
| KeyWard 1.1 | 4 | 4056 ± 89 |
| KeyWard 1.1 | 8 | 4201 ± 82 |
| KeyWard 1.1 | 16 | 4001 ± 71 |
| KeyWard 1.1 | 32 | 3871 ± 71 |
| KeyWard 1.5 | 1 | 2183 ± 104 |
| KeyWard 1.5 | 4 | 4802 ± 221 |
| KeyWard 1.5 | 8 | 5074 ± 219 |
| KeyWard 1.5 | 16 | 5267 ± 241 |
| KeyWard 1.5 | 32 | 5212 ± 217 |
| One index per role | 1 | 2366 ± 28 |
| One index per role | 4 | 7766 ± 30 |
| One index per role | 8 | 9679 ± 115 |
| One index per role | 16 | 9003 ± 150 |
| One index per role | 32 | 8572 ± 47 |
