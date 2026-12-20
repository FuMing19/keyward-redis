"""Command line.

  python -m experiments.run_all tests     correctness tests (about a minute)
  python -m experiments.run_all quick     small version of every experiment (about 10 minutes)
  python -m experiments.run_all full      the real run (hours); start it again to go on after a stop
  python -m experiments.run_all full e6   only one experiment of the real run
  python -m experiments.run_all report quick|full   tables and figures from the saved results
  python -m experiments.run_all show e1             print the log of one experiment (e0 to e6, e8; E7 is in e1)
"""
import glob
import json
import os
import subprocess
import sys
import time
import traceback

from . import common, e0_fidelity, e1_main, e2_budget, e3_scale, e4_random, e5_security, e6_integrity, e8_ablation

LOGS = os.path.join(common.ROOT, "evidence", "logs")
PARTS = [("e0_fidelity", e0_fidelity.run), ("e5_security", e5_security.run), ("e6_integrity", e6_integrity.run),
         ("e8_ablation", e8_ablation.run), ("e4_random", e4_random.run), ("e1_main", e1_main.run), ("e2_budget", e2_budget.run),
         ("e3_scale", e3_scale.run), ("e1_more_seeds", e1_main.more_seeds)]       # what is needed most comes first


class Tee:
    """Print to the screen and to the log file."""

    def __init__(self, path):
        self.file, self.screen = open(path, "a", encoding="utf8"), sys.__stdout__

    def write(self, text):
        self.file.write(text)
        self.screen.write(text)

    def flush(self):
        self.file.flush()
        self.screen.flush()


def alone():
    """Two runs at once would delete each other's data, so the second one must not start."""
    store = common.patient_store(common.address())
    others = sum(b"user=keyward_admin" in line for line in store.admin.one("CLIENT", "LIST").splitlines()) - 1
    store.admin.close()
    if others:
        raise SystemExit("Another run is still using Redis. Wait for it, or stop it with: docker compose down --remove-orphans")


def experiments(mode, only=""):
    alone()
    if mode == "full" and not common.git_commit():
        raise SystemExit("This folder has no Git commit, and every raw result stores the commit it was made with. "
                         "Get the repository with git clone, as the README shows, or commit your copy first.")
    run = common.Run(mode)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    os.makedirs(LOGS, exist_ok=True)
    sys.stdout = Tee(os.path.join(LOGS, f"{mode}_{stamp}.log"))
    common.say(f"KeyWard experiments, {mode} run, started {time.strftime('%A %d %B %Y, %H:%M:%S %Z')}")
    run.connect()
    env = common.environment(run)
    with open(run.path(f"environment_{stamp}"), "w", encoding="utf8") as f:
        json.dump(env, f, indent=1)
    common.say(f"settings {run.settings_hash}, code {run.code_hash}, Git commit {env['git_commit'] or 'none (not committed yet)'}")
    common.say(f"{env['cpu']}, {env['logical_cpus']} logical processors, {env['memory']}, Redis {env['redis']}, kernel {env['kernel']}")
    common.say()
    start, failed = time.time(), []
    for title, part in [p for p in PARTS if p[0].startswith(only) or p[0] == "e0_fidelity"]:       # all others need E0
        common.say(f"=== {title} ===")
        begin = time.time()
        try:
            part(run)
            common.say(f"=== {title} finished in {(time.time() - begin) / 60:.1f} minutes ===")
        except Exception:                                   # one broken part must not cost the whole night
            failed.append(title)
            print(traceback.format_exc())
            common.say(f"=== {title} FAILED after {(time.time() - begin) / 60:.1f} minutes ===")
            run.store = None                                # start the next part on a new connection
            run.connect()
        common.say()
    minutes = (time.time() - start) / 60
    if failed:
        common.say(f"NOT FINISHED after {minutes:.0f} minutes. Failed: {', '.join(failed)}. Start the same command again.")
    else:
        common.say(f"ALL EXPERIMENTS FINISHED in {minutes:.0f} minutes")
    from . import report
    report.build(mode)
    common.say(f"this run is in the file evidence/logs/{mode}_{stamp}.log")
    sys.exit(1 if failed else 0)


def show(what):
    """Print one experiment from the newest log in which it really ran (not only "already done")."""
    for path in sorted(glob.glob(os.path.join(LOGS, "*.log")), key=lambda p: p[-19:], reverse=True):       # by date and time
        section, on = [], False
        with open(path, encoding="utf8") as f:
            for line in f:
                if f"=== {what}" in line and not on:
                    on = True
                if on:
                    section.append(line)
                if on and len(section) > 1 and ("finished in" in line or "FAILED" in line) and "===" in line:
                    break
        if any(x.strip() and "===" not in x and "already done" not in x for x in section):
            name = os.path.relpath(path, common.ROOT).replace(os.sep, "/")
            print("".join(section), end="")
            return print(f"(this was {section[0].split('===')[1].strip()}, from the file {name})")
    raise SystemExit(f"no log with {what} yet")


def main():
    args = sys.argv[1:] or ["help"]
    if args[0] == "tests":
        alone()
        sys.exit(subprocess.call([sys.executable, "-m", "pytest", "-v", "--color=no", "-p", "no:cacheprovider",
                                  os.path.join(common.ROOT, "tests")]))
    elif args[0] in ("quick", "full"):
        experiments(*args[:2])
    elif args[0] == "report":
        from . import report
        report.build(args[1] if len(args) > 1 else "full")
    elif args[0] == "show" and len(args) > 1:
        show(args[1])
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
