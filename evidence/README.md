# Evidence of the runs

This list was written before the runs. The logs and pictures are added after them.

- `logs/` is written by the code while it runs, with the time on every message. Nobody edits these files.
- `screenshots/` are taken by hand on the computer that ran the experiments, and the pictures are not edited. Where a run
  prints more than fits on the screen, the picture shows the end, with the name of the log file that holds the whole
  text. If something went wrong in a run, its picture stays here with a note.

| Screenshot | Shows | Command |
|---|---|---|
| `01_build.png` | The image is built | `docker compose build` |
| `02_tests.png` | All tests pass | `docker compose run --rm bench tests` |
| `03_versions.png` | Versions of Docker, Git and Redis | `docker version`, `git --version`, `docker compose exec redis redis-server --version` |
| `04_quick_end.png` | The small run works on this computer | the end of `docker compose run --rm bench quick` |
| `05_full_start.png` | The full run starts, with computer, commit, settings and code numbers | `docker compose run --rm bench full` |
| `06_full_end.png` | The full run ends, the objectives are checked, the check sum is printed | the end of the same run |
| `10_e0.png` to `18_e8.png` | The end of the output of each experiment | `docker compose run --rm bench show e0` (to `e6`, and `e8`; E7 is in `e1`) |
| `20_figures.png` | The figures that the code made from the raw results | the folder `results/full/figures` |
