**Accuracy with the same total search effort: each key a role searches gets the total divided by the number of keys, rounded, at least 1, so the EF spent can be slightly above or below the total (marked where above)**

| policy | total EF allowed | method | EF really spent | recall@10 |
|---|---|---|---|---|
| erbac | 20 | One index per role | 20 | 0.959 |
| erbac | 20 | KeyWard 1.1 | 33 (more than allowed) | 0.572 |
| erbac | 20 | KeyWard 1.5 | 20 | 0.729 |
| erbac | 50 | One index per role | 50 | 0.994 |
| erbac | 50 | KeyWard 1.1 | 51 (more than allowed) | 0.694 |
| erbac | 50 | KeyWard 1.5 | 50 | 0.925 |
| erbac | 100 | One index per role | 100 | 0.999 |
| erbac | 100 | KeyWard 1.1 | 100 | 0.853 |
| erbac | 100 | KeyWard 1.5 | 100 | 0.977 |
| tree | 20 | One index per role | 20 | 0.969 |
| tree | 20 | KeyWard 1.1 | 20 | 0.897 |
| tree | 20 | KeyWard 1.5 | 20 | 0.932 |
| tree | 50 | One index per role | 50 | 0.997 |
| tree | 50 | KeyWard 1.1 | 49 | 0.982 |
| tree | 50 | KeyWard 1.5 | 50 | 0.988 |
| tree | 100 | One index per role | 100 | 1.000 |
| tree | 100 | KeyWard 1.1 | 100 | 0.997 |
| tree | 100 | KeyWard 1.5 | 100 | 0.998 |
