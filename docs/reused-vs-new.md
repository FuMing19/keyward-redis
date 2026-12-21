# What is reused and what is new

| Part | Where it comes from |
|---|---|
| Redis 8.12.2, its Vector Sets (HNSW search), access control lists and transactions | Redis Open Source, the official Docker image, used unchanged. Its licences are listed at https://redis.io/legal/licenses/ |
| AG News articles | Public dataset of news articles for research. The script downloads it from https://github.com/mhjabreel/CharCnn_Keras and checks its SHA-256. It is not copied into this repository |
| en_core_web_md 3.8.0 word vectors | spaCy, MIT licence, https://github.com/explosion/spacy-models, installed unchanged |
| Permission generators (tree, ERBAC, uniform) | Written for this project from the description in the HoneyBee paper [1] |
| HoneyBee partitioning | **Our re-implementation** of Algorithm 1 in [1], for Redis. The authors' own code (https://github.com/rjzhb/VectorSearch-RBAC, found after the runs) is written for PostgreSQL with pgvector, so it was not used here. Where the paper is open (what to do when the largest partition cannot be improved), we chose the reading that helps HoneyBee |
| SIEVE index selection | **Our re-implementation** of the greedy rule in [2] for role filters. The authors' code (https://github.com/BillyZhaohengLi/SIEVE-vldb25, read at commit 9f128f4) has no licence file at its top level, so nothing from it is copied. Its brute-force branch is left out, because Redis Vector Sets offer no ready-made filter bitmap |
| Grouping documents by their exact set of roles | Also found in Veda [3], a preprint of May 2026; credited in the report |
| The purity rule tied to Redis key permissions, the planner, the set cover for rare role sets, the cost of permission changes in the planner | New in this project |
| Experiments, misuse tests, crash tests, report builder | New in this project |

[1] H. Zhong, M. Lentz, N. Narodytska, A. Szekeres, K. Rong. "HoneyBee: Efficient Role-based Access Control for Vector
Databases via Dynamic Partitioning." Proceedings of the ACM on Management of Data 4(1), 2026. https://doi.org/10.1145/3786625

[2] Z. Li, S. Huang, W. Ding, Y. Park, J. Chen. "SIEVE: Effective Filtered Vector Search with Collection of Indexes."
Proceedings of the VLDB Endowment 18(11), 4723-4736, 2025. https://doi.org/10.14778/3749646.3749725

[3] Han, Chakraborty, Mehrotra. "Don't Stir the Pot! Authorized Vector Data Retrieval via Access-Aware Indexing."
arXiv 2605.01342, 2026. Not peer-reviewed.

## Why some numbers differ from the HoneyBee paper

| | Paper | Here | Reason |
|---|---|---|---|
| Copies with one index per role, tree | 3.5 | 3.9 | The paper gives 3 to 4 children per role, not the exact shape. Ours has 100 roles with 4 children each |
| ERBAC | 7.0 | about 7.0 | |
| Uniform | 3.8 | about 2.8 | The paper's text gives the range of documents per role, not the exact counts |
| Speed against one shared index | up to 13.5 times faster than PostgreSQL row-level security | see `results/full/tables` | Not comparable one to one: another database and another filter. Redis filters inside the index search |

## Where the results come from

The experiments of the report are run by the group on its own laptop. Each raw folder has an `environment` file with the
processor, the memory and the program versions of the computer that made it.
