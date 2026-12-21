# Evidence of the runs

- `logs/` is written by the code while it runs, with the time on every message. Nobody edits these files.
  - `full_20261221_045906.log` is the full run behind the report, made with commit `736531c`.
  - `quick_20261221_040236.log` is the small test run on the same laptop. It was made just before the first commit, so
    it says "Git commit none".
- `screenshots/` were taken by hand on the laptop that ran the experiments, and the pictures are not edited. Where a
  run prints more than fits on the screen, the picture shows the end, with the name of the log file that holds the
  whole text.

| Screenshot | Shows | Command |
|---|---|---|
| `01_build.png` | The image is built | `docker compose build` |
| `02_tests.png` | All 31 tests pass | `docker compose run --rm bench tests` |
| `03_versions.png` | Versions of Docker, Git and Redis | `docker version`, `git --version`, `docker compose exec redis redis-server --version` |
| `04_quick_end.png` | The end of the small run | `docker compose run --rm bench quick` |
| `05_full_start.png` | The start of the full run, with the computer, commit, settings and code numbers. Above it, the push of the code and the tag `before-final-runs` to GitHub | `docker compose run --rm bench full` |
| `06_full_end.png` | The end of the full run: the objectives and the check sum | the same run |
| `10_e0.png` | The output of E0. Above it, the push of the results to GitHub | `docker compose run --rm bench show e0` |
| `11_e1.png` to `16_e6.png`, `18_e8.png` | The end of the output of E1 to E6 and E8 | `docker compose run --rm bench show e1` (to `e6`, and `e8`; E7 is in `e1`) |
| `20_figures.png` | The 10 figures made at the end of the full run (commit `f2f6fc2`); replaced by the remade ones in `22_figures.png` | the folder `results/full/figures` |
| `21_report.png` | The tables and figures made again on 21 December 2026 with the clearer `experiments/report.py`: the date, the same objectives, "made from 73 raw files" and the same check sum. Above it, the push of commit `e005fac` | `Get-Date`, then `docker compose run --rm bench report full` |
| `22_figures.png` | The 11 remade figures, with the new `e1_p95_8_clients` | the folder `results/full/figures` |

`11_e1.png` shows the end of `e1_main` (seeds 1 to 3); seeds 4 and 5 (`e1_more_seeds`) are in the log.
