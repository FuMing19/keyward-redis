# Cases small enough to do by hand

## HoneyBee's algorithm

The algorithm starts with one partition that serves every role. It takes the largest partition that
serves more than one role, opens an empty one, and moves roles over one at a time. Each time it picks
the role with the best drop in cost per added copy. The cost of a partition is log(size), counted once
for every role that searches it.

**Case 1.** Roles A and B both read documents 1 to 6. Role C reads 7 to 12. Budget 1.5 copies.

| Move | Sizes after | Cost before | Cost after | Added copies |
|---|---|---|---|---|
| A | {B, C} 12, {A} 6 | 3 log 12 | 2 log 12 + log 6 | 6 |
| B | {A, C} 12, {B} 6 | 3 log 12 | 2 log 12 + log 6 | 6 |
| **C** | {A, B} 6, {C} 6 | 3 log 12 | 3 log 6 | **0** |

Moving C costs no copy and saves the most, so C moves. Moving A or B next to C would make that partition
12 documents again, which costs more. Splitting A from B saves nothing, because both read the same six
documents. Result: {A, B} and {C}.

**Case 2.** Role A reads documents 1 to 8 and role B reads 5 to 12. Together they read 12 documents.
Splitting them lowers the cost from 2 log 12 to 2 log 8 and stores 16 documents, 1.33 copies each. With a
budget of 1.5 the split is allowed: {A} and {B}. With a budget of 1.2 it is not, even with the 6% margin
the paper reports (1.27): {A, B} stays together.

**Case 3, two splits.** A reads 1 to 4, B reads 5 to 10, C reads 11 to 18. No document is shared, so no move costs
a copy and only the saving counts. First move: A saves 3 log 18 - 2 log 14 - log 4 = 2.01, B saves 1.91, C saves
1.99, so A moves. Putting B or C next to A would cost more than it saves, so the first split ends with {B, C} and
{A}. The largest partition with two roles is now {B, C}, 14 documents. Splitting it saves
2 log 14 - log 6 - log 8 = 1.41. Result: {A}, {B} and {C}.

## KeyWard's planner

Roles A, B and C, 12 documents: 6 for A and B, 3 for all three, 1 only for C, 2 only for A. Budget 1.5 copies, so at
most 18 stored. Searching a key with n documents costs 0.1 + 0.01 log2(1 + n) ms, and every role searches equally often.

Start: one key per role. A holds 11, B 9 and C 4, together 24 copies, 2.0 per document.

| Shared key to add | Documents that can use it | Copies saved | Added search time | Saved per ms |
|---|---|---|---|---|
| **{A, B}** | 6 of A and B, 3 of all three | 6 + 3 = 9 | 2/3 x (0.1 + 0.01 log2 10) = 0.089 ms | **101** |
| {A, B, C} | 3 of all three | 3 x 2 = 6 | 1 x (0.1 + 0.01 log2 4) = 0.120 ms | 50 |

The key {A, B} is added. Now 24 - 9 = 15 copies are stored, within the budget of 18, so the planner stops.

| Key | Holds | Who may open it |
|---|---|---|
| shared {A, B} | 9 documents: the 6 of A and B, and the 3 of all three | A and B, who may read all 9 |
| own key of A | its 2 private documents | A |
| own key of B | nothing, so it does not exist in Redis | B |
| own key of C | 4 documents: the 3 of all three, and its private one | C |

Result: 1.25 copies per document. A searches two keys, B one, C one. No key holds a document that one of its
roles may not read.

**Permission changes.** C gets a document of A and B: it is added to C's own key, 1 command. B loses a document of A
and B: it leaves the shared key and goes into A's own key, 2 commands. In general a role that gets a document costs
1 command, and a role that loses one costs as many commands as the shared key has roles.

**Change weights.** A and B share 10 documents, C and D share another 10. Budget 1.5, so one shared key is enough.
Without change weights the planner may give it to A and B. If the rights of the documents of A and B change often, a
shared key there costs 2 commands per lost right in place of 1, so the planner gives the shared key to C and D.

`docker compose run --rm bench tests` checks all of these cases.
