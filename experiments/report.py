"""Tables and figures, made only from the files in results/<mode>/raw. Nothing here is typed by hand."""
import csv
import glob
import hashlib
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FuncFormatter, LogLocator, NullLocator
from scipy import stats

from .common import ROOT, Run, say

NAMES = {"shared": "Shared index + filter", "per_role": "One index per role", "honeybee": "HoneyBee*", "sieve": "SIEVE*",
         "classes": "One index per class", "keyward_1.1": "KeyWard 1.1", "keyward_1.5": "KeyWard 1.5",
         "keyward_1.5_snapshot": "KeyWard 1.5, snapshot"}
ORDER = list(NAMES)
NAMES["keyward_1.5_no_key_rules"] = "KeyWard 1.5 without key rules"
INK, GREY, GRID, OURS, OTHER = "#191919", "#666666", "#e3e3e3", "#257de0", "#9aa3ad"
LINES = {"shared": ("#f47230", "s"), "honeybee": ("#00b894", "^"), "sieve": ("#6a4ce2", "D"),
         "per_role": ("#f2a600", "v"), "keyward_1.5": ("#257de0", "o"), "keyward_1.1": ("#84b9f3", "o")}
PANELS = {"tree": "(a) Tree policy", "erbac": "(b) ERBAC policy"}
MODES = {"threads": "a thread for every key search", "small_keys_main_thread": "small keys searched in the main thread"}
plt.rcParams.update({"font.family": "serif", "font.serif": ["STIXGeneral"], "mathtext.fontset": "stix", "font.size": 8,
                     "axes.edgecolor": GREY, "axes.labelcolor": INK, "xtick.color": GREY, "ytick.color": GREY,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
                     "grid.linewidth": 0.6, "axes.axisbelow": True, "axes.linewidth": 0.6, "legend.frameon": False})


class Report:
    def __init__(self, mode):
        self.mode, self.base = mode, os.path.join(ROOT, "results", mode)
        for folder in ("tables", "figures"):
            os.makedirs(os.path.join(self.base, folder), exist_ok=True)
        self.made, self.settings, self.ignored = [], Run(mode).settings_hash, set()

    def raw(self, pattern):
        out = []
        for path in sorted(glob.glob(os.path.join(self.base, "raw", pattern + ".json"))):
            with open(path, encoding="utf8") as f:
                result = json.load(f)
            if result["settings_hash"] == self.settings:
                out.append(result)
            else:
                self.ignored.add(os.path.basename(path))
        return out

    def checksums(self):
        """SHA-256 of every raw file, and one sum over all of them, printed at the end of a run."""
        files = sorted(f for f in glob.glob(os.path.join(self.base, "raw", "*")) if f.endswith((".json", ".npz")))
        lines = []
        for path in files:
            with open(path, "rb") as f:
                lines.append(f"{hashlib.sha256(f.read()).hexdigest()}  raw/{os.path.basename(path)}\n")
        with open(os.path.join(self.base, "SHA256SUMS.txt"), "w", encoding="utf8") as f:
            f.writelines(lines)
        return len(files), hashlib.sha256("".join(lines).encode()).hexdigest()

    def times(self, name):
        return np.load(os.path.join(self.base, "raw", name + ".npz"))

    def table(self, name, title, header, rows):
        """Write a table as CSV (exact numbers) and Markdown (easy to read)."""
        path = os.path.join(self.base, "tables", name)
        with open(path + ".csv", "w", newline="", encoding="utf8") as f:
            csv.writer(f, lineterminator="\n").writerows([header] + rows)
        with open(path + ".md", "w", encoding="utf8") as f:
            f.write(f"**{title}**\n\n| " + " | ".join(header) + " |\n|" + "---|" * len(header) + "\n")
            f.writelines("| " + " | ".join(str(c) for c in r) + " |\n" for r in rows)
        self.made.append(f"tables/{name}.csv")

    def figure(self, fig, name):
        fig.savefig(os.path.join(self.base, "figures", name + ".png"), dpi=400, bbox_inches="tight", pad_inches=0.03)
        plt.close(fig)
        self.made.append(f"figures/{name}.png")


def spread(values, digits=2):
    """Mean and standard deviation over the seeds."""
    v = np.asarray([x for x in values if x is not None], float)
    if not len(v):
        return "-"
    return f"{v.mean():.{digits}f}" + (f" ± {v.std(ddof=1):.{digits}f}" if len(v) > 1 else "")


def interval(values):
    """Half width of the 95% confidence interval of the mean (t distribution)."""
    v = np.asarray(values, float)
    return float(stats.t.ppf(0.975, len(v) - 1) * v.std(ddof=1) / np.sqrt(len(v))) if len(v) > 1 else float("nan")


def collect(results, mode, field):
    """method -> one value per seed"""
    out = {}
    for r in results:
        for m, row in r["rows"][mode].items():
            if row.get(field) is not None:
                out.setdefault(m, []).append(row[field])
    return {m: out[m] for m in ORDER if m in out}


FIELDS = [("p50 (ms)", "p50", 2), ("p95 (ms)", "p95", 2), ("p99 (ms)", "p99", 2), ("mean (ms)", "mean", 2), ("recall@10", "recall", 3),
          ("searches/s, 1 client", None, 0), ("searches/s, 8 clients", "qps8", 0), ("p95, 8 clients (ms)", "p95_8", 2),
          ("Redis CPU per search (ms)", "redis_cpu_ms", 2), ("copies per document", "copies", 2), ("memory (MB)", "memory_mb", 0),
          ("load time (s)", "load_s", 0), ("planning time (s)", "plan_s", 2), ("keys per search", "keys_per_search", 1),
          ("access rules per role", "rules_per_role", 1), ("commands when a role gets a document", "commands_grant", 2),
          ("commands when a role loses it", "commands_remove", 2), ("time to grant (ms)", "grant_p50_ms", 2),
          ("time to remove (ms)", "remove_p50_ms", 2), ("new access rules per grant", "access_rules_grant", 2),
          ("new access rules per removal", "access_rules_remove", 2), ("forbidden documents returned", "forbidden", 0)]


def comparison(rep, results, name, title):
    for mode, text in MODES.items():
        rows = []
        for m in collect(results, mode, "p50"):
            row = [NAMES[m]]
            for _, field, digits in FIELDS:
                if field is None:
                    row.append(spread([1000 / x for x in collect(results, mode, "mean")[m]], digits))
                else:
                    v = collect(results, mode, field).get(m)
                    row.append("-" if v is None else spread(v, digits))
            p95 = collect(results, mode, "p95")[m]
            row.append(f"± {interval(p95):.2f}" if len(p95) > 1 else "-")
            row.append(within_budget(results, mode, m))
            rows.append(row)
        for left_out in {x["not_run"]["label"] for x in results if x.get("not_run")}:
            keys = [x["not_run"]["keys_per_search"] for x in results if x.get("not_run")]
            rows.append([NAMES[left_out]] + ["not run" if f[1] != "keys_per_search" else spread(keys, 0) for f in FIELDS] + ["", ""])
        rep.table(f"{name}_{mode}", f"{title}; {text}; mean ± SD over {len(results)} seed(s); searches/s with 1 client = 1000 / mean time, "
                  "searches/s with 8 clients measured; keys per search and access rules per role are almost equal by design: a role's "
                  "login may read the keys it searches, and KeyWard also its own key while that key is empty; \"within its copy budget\" "
                  "is reported only by KeyWard's planner (budget 1.1 or 1.5 copies per document), \"-\" for the others, whose copies are "
                  "in the copies column (HoneyBee* and SIEVE* are built with a budget of 1.5)",
                  ["method"] + [f[0] for f in FIELDS] + ["95% interval of p95 over the seeds", "within its copy budget"], rows)


def within_budget(results, mode, m):
    """KeyWard's planner reports whether it stayed within its budget of copies; the other methods have none."""
    rows = [x["rows"][mode][m] for x in results]
    if "reached_budget" not in rows[0]:
        return "-"
    missed = [r["copies"] for r in rows if not r["reached_budget"]]
    if not missed:
        return "yes"
    return f"no, {np.mean(missed):.2f} copies > {m.split('_')[1]}, in {len(missed)} of {len(rows)} seed(s)"


def paired(rep, results, ours="keyward_1.5", draws=2000):
    """The same query under two methods. Wilcoxon signed-rank test with Holm's correction over all tests of a
    policy, and the size of the difference: the ratio of the medians, with a 95% interval from drawing whole
    roles (not single queries) with replacement, because queries of one role use the same keys."""
    for kind in sorted({r["policy"] for r in results}):
        mine = [r for r in results if r["policy"] == kind]
        files = [rep.times(r["experiment"]) for r in mine]
        group = np.concatenate([f["role"] + 1000 * i for i, f in enumerate(files)])
        members = [np.flatnonzero(group == g) for g in np.unique(group)]
        rng, tests = np.random.default_rng(0), []
        picks = [np.concatenate([members[j] for j in rng.integers(len(members), size=len(members))]) for _ in range(draws)]
        for m in [m for m in ORDER if m != ours and f"{m}|threads" in files[0]]:
            a = np.concatenate([f[f"{m}|threads"] for f in files])
            b = np.concatenate([f[f"{ours}|threads"] for f in files])
            ratio = [np.median(a[p]) / np.median(b[p]) for p in picks]
            faster = sum(np.median(f[f"{m}|threads"]) > np.median(f[f"{ours}|threads"]) for f in files)
            ranks = stats.rankdata(np.abs(a - b))
            effect = float((ranks[a > b].sum() - ranks[a < b].sum()) / ranks.sum())
            tests.append([m, len(a), float(np.median(a) / np.median(b)), *np.percentile(ratio, [2.5, 97.5]), effect,
                          f"{faster} of {len(files)}", float(stats.wilcoxon(a, b).pvalue)])
        worst = 0.0
        for rank, i in enumerate(np.argsort([t[7] for t in tests])):
            worst = max(worst, min(1.0, tests[i][7] * (len(tests) - rank)))
            tests[i].append(worst)
        rep.table(f"e1_{kind}_paired_test", f"{kind} policy: median time of each method divided by that of KeyWard 1.5, the same "
                  f"queries under both ({len(files)} seed(s), {len(a) // len(files):,} queries each); a ratio above 1 and a positive effect "
                  "mean KeyWard 1.5 is faster, below 1 and negative that it is slower; 95% interval from resampling whole roles",
                  ["method", "pairs", "ratio of medians", "95% low", "95% high", "rank-biserial effect", "seeds where KeyWard is faster",
                   "p (Wilcoxon, Holm)"],
                  [[NAMES[t[0]], t[1], f"{t[2]:.2f}", f"{t[3]:.2f}", f"{t[4]:.2f}", f"{t[5]:.2f}", t[6],
                    "< 0.001" if t[8] < 0.001 else f"{t[8]:.3f}"] for t in tests])


def by_rights(rep, results, limits=(0.02, 0.05, 0.10, 1.0)):
    """Median search time for roles that may read little or much (the selectivity of the permission)."""
    rows = []
    for kind in sorted({r["policy"] for r in results}):
        files = [rep.times(r["experiment"]) for r in results if r["policy"] == kind]
        share, low = np.concatenate([f["readable_share"] for f in files]), 0.0
        for high in limits:
            inside = (share >= low) & (share < high) if high < 1 else share >= low
            for m in [m for m in ORDER if f"{m}|threads" in files[0]]:
                ms = np.concatenate([f[f"{m}|threads"] for f in files])[inside]
                if len(ms):
                    rows.append([kind, f"{low * 100:.0f}-{high * 100:.0f}%", int(inside.sum()), NAMES[m], f"{np.median(ms):.2f}",
                                 f"{np.percentile(ms, 95):.2f}"])
            low = high
    rep.table("e1_by_readable_share", "Search time by the share of documents the role may read",
              ["policy", "role may read", "searches", "method", "p50 (ms)", "p95 (ms)"], rows)


def mixed(rep, results):
    """E7: searches mixed with permission changes, 8 clients."""
    rows = []
    for kind in sorted({r["policy"] for r in results}):
        box = {}
        for r in results:
            for x in r.get("mixed", ()) if r["policy"] == kind else ():
                box.setdefault((x["share"], x["label"]), []).append(x)
        for share, m in sorted(box, key=lambda k: (k[0], ORDER.index(k[1]))):
            rows.append([kind, f"{share * 100:.0f}%", NAMES[m]] + [spread([x[f] for x in box[share, m]], d) for f, d in
                        (("qps", 0), ("changes_per_s", 0), ("p50", 2), ("p95", 2), ("change_p50_ms", 2), ("change_p95_ms", 2))])
    if rows:
        rep.table("e7_mixed", "Searches mixed with permission changes, 8 clients", ["policy", "share of changes", "method", "searches/s",
                  "changes/s", "search p50 (ms)", "search p95 (ms)", "change p50 (ms)", "change p95 (ms)"], rows)


def bars(ax, values, label, digits=2):
    """Horizontal bars, one per method, ours in blue. Error bars are the SD over the seeds. A bar more than three
    times as long as all others is cut at the edge of the axis, so that the others stay readable, and its value is
    printed inside it with "(bar cut)", and two white strokes mark the break."""
    names = list(values)
    y = np.arange(len(names))[::-1]
    mean = [np.mean(values[m]) for m in names]
    sd = [np.std(values[m], ddof=1) if len(values[m]) > 1 else 0 for m in names]
    ends = [m + s for m, s in zip(mean, sd)]
    top, cut = max(ends) or 1, None
    if len(names) > 2:
        i = int(np.argmax(mean))
        rest = max(e for j, e in enumerate(ends) if j != i)
        if mean[i] > 3 * rest > 0:
            top, cut = rest, i
    shown = [top * 1.16 if i == cut else m for i, m in enumerate(mean)]
    ax.barh(y, shown, height=0.58, color=[OURS if m.startswith("keyward") or m == "complete" else OTHER for m in names])
    keep = [i for i in range(len(names)) if i != cut and sd[i]]
    if keep:
        ax.errorbar([mean[i] for i in keep], [y[i] for i in keep], xerr=[sd[i] for i in keep], fmt="none", ecolor=INK,
                    elinewidth=0.8, capsize=2)
    for i, (yy, m, s) in enumerate(zip(y, mean, sd)):
        if i == cut:
            ax.text(top * 0.03, yy, f"{m:.{digits}f}" + (f" ± {s:.{digits}f}" if s else "") + " (bar cut)", va="center", ha="left",
                    color=INK, fontsize=7)
            for x0 in (top * 1.06, top * 1.09):                 # a break: the bar goes on beyond the axis
                ax.plot([x0 - top * 0.012, x0 + top * 0.012], [yy - 0.36, yy + 0.36], color="white", lw=1.6,
                        solid_capstyle="butt", zorder=3)
        else:
            ax.text(m + s + top * 0.02, yy, f"{m:.{digits}f}", va="center", color=INK, fontsize=7)
    ax.set_yticks(y, [NAMES.get(m, m) for m in names], color=INK)
    ax.set_xlim(0, top * 1.18)
    ax.set_xlabel(label)
    ax.grid(axis="y", visible=False)
    ax.tick_params(length=0)


def lines(ax, series, xlabel, ylabel, logx=False, logy=False, ticks=None):
    for m, (x, values) in series.items():
        color, marker = LINES[m]
        mean = np.array([np.mean(v) for v in values])
        sd = np.array([np.std(v, ddof=1) if len(v) > 1 else 0 for v in values])
        ax.plot(x, mean, color=color, marker=marker, ms=4.5, lw=1.5, mec="white", mew=0.6, label=NAMES[m],
                ls="--" if m == "keyward_1.1" else "-")
        ax.fill_between(x, mean - sd, mean + sd, color=color, alpha=0.12, lw=0)
    if logx:
        ax.set_xscale("log")
    if logy:
        ax.set_yscale("log")
        ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 5)))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.yaxis.set_minor_locator(NullLocator())
    else:
        ax.margins(y=0.12)
        ax.set_ylim(bottom=0)
    if ticks:
        ax.set_xticks(ticks, [f"{t:,}" for t in ticks])
        ax.minorticks_off()
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.tick_params(length=2)


def main_figures(rep, results):
    kinds = [k for k in ("tree", "erbac") if any(r["policy"] == k for r in results)]
    for mode, field, name, label in [(m, "p95", f"e1_p95_{m}", "95th percentile search time (ms)") for m in MODES] + \
            [("threads", "p95_8", "e1_p95_8_clients", "95th percentile search time, 8 clients (ms)")]:
        fig, axes = plt.subplots(1, len(kinds), figsize=(7.1, 1.9), squeeze=False)      # each panel names its own bars
        for ax, kind in zip(axes[0], kinds):
            values = collect([r for r in results if r["policy"] == kind], mode, field)
            bars(ax, values, label)
            ax.set_title(PANELS[kind], fontsize=8, color=INK)
        fig.tight_layout()
        rep.figure(fig, name)


def scale_figure(rep, main, small, mode="threads"):
    tree = [r for r in main if r["policy"] == "tree"] + small
    sizes = sorted({r["documents"] for r in tree})
    picked = ["shared", "honeybee", "sieve", "keyward_1.1", "keyward_1.5", "per_role"]
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.3))
    if len(sizes) > 1:
        series = {m: (sizes, [[r["rows"][mode][m]["p95"] for r in tree if r["documents"] == n] for n in sizes]) for m in picked}
        lines(axes[0], series, "Documents", "95th percentile search time (ms)", logx=True, logy=True, ticks=sizes)
    curves = {}
    for r in [r for r in main if r["policy"] == "tree"]:
        for c in r["clients"]:
            if c["mode"] == mode and c["label"] in picked:
                curves.setdefault(c["label"], {}).setdefault(c["clients"], []).append(c["qps"])
    if curves:
        counts = sorted(next(iter(curves.values())))
        lines(axes[1], {m: (counts, [curves[m][c] for c in counts]) for m in picked if m in curves},
              "Clients searching at the same time", "Searches per second", logx=True, ticks=counts)
        rows = [[NAMES[m], c, spread(curves[m][c], 0)] for m in picked if m in curves for c in counts]
        docs = next(r["documents"] for r in main if r["policy"] == "tree")
        seeds = sum(r["policy"] == "tree" for r in main)
        s = Run(rep.mode).s
        rep.table(f"e3_clients_{mode}", f"Searches per second with more clients, tree policy, {docs:,} documents, {MODES[mode]}; measured in "
                  f"{s['client_rounds']} rounds, each with one window of {s['client_seconds']:g} s per method and number of clients (the "
                  f"methods in a new random order in every round); mean ± SD over {seeds} seed(s)",
                  ["method", "clients", "searches/s"], rows)
    handles, labels = axes[0].get_legend_handles_labels()
    if not handles:
        handles, labels = axes[1].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=6, fontsize=7, bbox_to_anchor=(0.5, 1.04), handlelength=1.8, columnspacing=1.2)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    rep.figure(fig, f"e3_scalability_{mode}")


def curve_figure(rep, main):
    """Accuracy against time, with every method's search effort made smaller and larger."""
    kinds = [k for k in ("tree", "erbac") if any(r["policy"] == k for r in main)]
    fig, axes = plt.subplots(1, len(kinds), figsize=(7.1, 2.3), squeeze=False)
    rows = []
    for ax, kind in zip(axes[0], kinds):
        points = {}
        for r in main:
            for p in r["effort_curve"] if r["policy"] == kind else ():
                points.setdefault(p["label"], {}).setdefault(p["factor"], []).append(p)
        for m in [m for m in ORDER if m in points]:
            by = [points[m][f] for f in sorted(points[m])]
            recall, ms = [np.mean([p["recall"] for p in ps]) for ps in by], [np.mean([p["p50"] for p in ps]) for ps in by]
            rows += [[kind, NAMES[m], f, " / ".join(str(e) for e in sorted({p["ef"] for p in ps})),
                      " / ".join(str(e) for e in sorted({p["filter_ef"] for p in ps if p["filter_ef"]})) or "-",
                      spread([p["recall"] for p in ps], 3), spread([p["p50"] for p in ps]),
                      spread([p["p95"] for p in ps])] for f, ps in zip(sorted(points[m]), by)]
            if m in LINES:
                ax.plot(recall, ms, color=LINES[m][0], marker=LINES[m][1], ms=4.5, lw=1.5, mec="white", mew=0.6, label=NAMES[m],
                        ls="--" if m == "keyward_1.1" else "-")
        ax.set_yscale("log")
        ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 5)))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.set_xlabel("Recall of the 10 nearest documents (recall@10)")
        ax.set_ylabel("Median search time (ms)")
        ax.set_title(PANELS[kind], fontsize=8, color=INK)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=6, fontsize=7, bbox_to_anchor=(0.5, 1.04), handlelength=1.8, columnspacing=1.2)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    rep.figure(fig, "e1_recall_against_time")
    rep.table("e1_recall_against_time", "Every method with its tuned search effort multiplied by a factor; the EF per key is never "
              "below k = 10, so for a method without a filter a factor below 1 changes nothing where its tuned EF is already 10 (a "
              "method with a filter still changes its FILTER-EF); EF values differ between seeds because every seed is tuned on its own",
              ["policy", "method", "factor", "EF (per seed)", "FILTER-EF (per seed)", "recall@10", "p50 (ms)", "p95 (ms)"], rows)


def budget_figure(rep, results, small):
    fig, ax = plt.subplots(figsize=(3.45, 2.3))
    rows = []
    for method, label in (("honeybee", "honeybee"), ("keyward", "keyward_1.5")):
        text = {"honeybee": "HoneyBee*", "keyward": "KeyWard"}[method]
        points = {}
        for r in results:
            for row in r["rows"]:
                if row["method"] == method:
                    points.setdefault(row["budget"], []).append(row)
        x = [np.mean([p["copies"] for p in points[b]]) for b in sorted(points)]
        lines(ax, {label: (x, [[p["p95"] for p in points[b]] for b in sorted(points)])}, "Copies stored per document",
              "95th percentile search time (ms)")
        for b in sorted(points):
            rows.append([text, b] + [spread([p[f] for p in points[b]], d) for f, d in
                                       (("copies", 2), ("memory_mb", 0), ("p50", 2), ("p95", 2), ("recall", 3), ("keys_per_search", 1))])
    same = [r for r in small if r["documents"] == results[0]["documents"]]
    for m in ("shared", "per_role"):
        if same:
            ax.plot(np.mean([r["rows"]["threads"][m]["copies"] for r in same]), np.mean([r["rows"]["threads"][m]["p95"] for r in same]),
                    marker=LINES[m][1], color=LINES[m][0], ms=5, ls="none", label=NAMES[m])
    ax.autoscale(axis="y")                                  # make room for the two single points
    ax.margins(y=0.12)
    ax.set_ylim(bottom=0)
    ax.get_lines()[-3 if same else -1].set_label("KeyWard")
    ax.legend(fontsize=7)
    rep.figure(fig, "e2_budget")
    rep.table("e2_budget", f"Storage budget against search time, tree policy, {results[0]['documents']:,} documents, one client, "
              f"a thread for every key search, mean ± SD over {len(results)} seed(s)", ["method", "budget", "copies", "memory (MB)", "p50 (ms)",
                                                                              "p95 (ms)", "recall@10", "keys per search"], rows)


def security(rep, results):
    tests = [("filter forgotten", "filter_forgotten"), ("filter injected", "filter_injected"),
             ("other roles' keys", "other_keys"), ("change of user", "change_user")]
    rows, off = [], {}
    for user in ("off", "on"):
        for label in [m for m in NAMES if any(r["label"] == m for r in results[0]["rows"])]:
            mine = [r for x in results for r in x["rows"] if r["label"] == label and r["default_user"] == user]
            row = [NAMES[label], user]
            for _, t in tests:
                pct = [r[t + "_leaking_searches_pct"] for r in mine]
                row.append("-" if None in pct else f"{np.mean(pct):.1f}% ({sum(r[t + '_forbidden_docs'] for r in mine):,} docs)")
                if t == "filter_forgotten" and user == "off" and label in ORDER:
                    off[label] = pct
            rows.append(row + [sum(r["commands_accepted"] for r in mine), sum(r["unclear"] for r in mine)])
    rep.table("e5_security", f"Searches that returned a forbidden document, {results[0]['documents']:,} documents, tree policy, "
              f"{len(results)} seed(s), every role's own login", ["method", "default user"] + [t for t, _ in tests] +
              ["other commands accepted", "unclear answers"], rows)
    fig, ax = plt.subplots(figsize=(3.45, 1.8))
    bars(ax, off, "Searches that leak when the filter is forgotten (%)", 0)
    rep.figure(fig, "e5_filter_forgotten")


def ablation(rep, results):
    names = {"complete": "Complete KeyWard", "no_set_cover": "Without set cover", "no_search_weights": "Without search weights",
             "no_change_weights": "Without change weights", "no_copies": "Without copies"}
    NAMES.update(names)
    rows, panels = [], {}
    for budget in sorted({r["budget"] for r in results}):
        for label, text in names.items():
            mine = [row for r in results if r["budget"] == budget for row in r["rows"] if row["label"] == label]
            same = sum(m["same_keys_as_complete"] for m in mine)
            rows.append([budget, text] + [spread([m[f] for m in mine], d) for f, d in
                        (("p50", 2), ("p95", 2), ("mean", 2), ("recall", 3), ("copies", 2), ("keys_per_search", 1), ("commands_grant", 2),
                         ("commands_remove", 2), ("remove_p50_ms", 2))] + [f"{same} of {len(mine)}"])
            for f in ("p95", "copies", "commands_remove"):
                panels.setdefault((budget, f), {})[label] = [m[f] for m in mine]
    rep.table("e8_ablation", f"KeyWard with one part removed, tree policy, {results[0]['documents']:,} documents, skewed searches and "
              f"changes, mean ± SD over {len({r['seed'] for r in results})} seed(s) per budget",
              ["budget", "variant", "p50 (ms)", "p95 (ms)", "mean (ms)", "recall@10", "copies", "keys per search", "commands to grant",
               "commands to remove", "removal p50 (ms)", "seeds with the same keys as complete"], rows)
    for budget in sorted({r["budget"] for r in results}):
        fig, axes = plt.subplots(1, 3, figsize=(7.1, 1.6))
        for ax, (f, text) in zip(axes, (("p95", "95th percentile search time (ms)"), ("copies", "Copies per document"),
                                        ("commands_remove", "Commands when a role loses a right"))):
            bars(ax, panels[budget, f], text)
            if ax is not axes[0]:                           # the same five rows in every panel
                ax.set_yticklabels([])
        fig.tight_layout()
        rep.figure(fig, f"e8_ablation_budget_{budget}")


def pooled_effort(results):
    """Accuracy with the same total search effort, as means over the seeds."""
    box = {}
    for r in results:
        for x in r["equal_effort"]:
            box.setdefault((x["total_ef"], x["label"]), []).append(x)
    return [{"total_ef": t, "label": m, **{f: float(np.mean([x[f] for x in xs])) for f in ("spent_ef", "recall")}}
            for (t, m), xs in box.items()]


def objectives(rep, main, e5, changes, crash):
    """Check the five objectives of docs/protocol.md."""
    rows = []
    if e5 and crash:
        off = [r for x in e5 for r in x["rows"] if r["label"] in ("keyward_1.1", "keyward_1.5") and r["default_user"] == "off"]
        control = sum(r["forbidden_docs"] for x in e5 for r in x["rows"]
                      if r["label"] == "keyward_1.5_no_key_rules" and r["default_user"] == "off")
        bad, after = (sum(r["forbidden_docs"] + r["commands_accepted"] + r["unclear"] for r in off), sum(crash["attacks_after_crash"].values()))
        rows.append(["O1 security", "default user off: 0 forbidden documents, accepted commands and unclear answers in every misuse test, also "
                     "after a crash; the control without key rules must leak",
                     f"{bad} before and {after} after the crash test; control {control:,}", "met" if bad == 0 and after == 0 and control else "not met"])
    else:
        rows.append(["O1 security", "see docs/protocol.md", "E5 or E6 is not finished", "not tested"])
    for kind in sorted({r["policy"] for r in main}):
        mine = [r for r in main if r["policy"] == kind]
        for field, clients in (("p95", 1), ("p95_8", 8)):
            v = {m: np.mean(x) for m, x in collect(mine, "threads", field).items()}
            kw, sh, hb = v["keyward_1.5"], v["shared"], v["honeybee"]
            rows.append([f"O2 speed, {kind}, {clients} client(s)", "p95 at most half of shared, not above HoneyBee*",
                         f"KeyWard {kw:.2f} ms, shared {sh:.2f} ms, HoneyBee* {hb:.2f} ms", "met" if kw <= sh / 2 and kw <= hb else "not met"])
        v = {m: np.mean(x) for m, x in collect(mine, "threads", "memory_mb").items()}
        ratio = v["keyward_1.5"] / v["shared"]
        rows.append([f"O3 memory, {kind}", "at most 1.5 times the shared index, not above HoneyBee*",
                     f"{ratio:.2f} times; HoneyBee* {v['honeybee'] / v['shared']:.2f} times",
                     "met" if ratio <= 1.5 and v["keyward_1.5"] <= v["honeybee"] else "not met"])
        v = {m: np.mean(x) for m, x in collect(mine, "threads", "recall").items()}
        low = min(v, key=v.get)
        rows.append([f"O4 accuracy, {kind}", "recall@10 at least 0.95 for every method", f"lowest {v[low]:.3f} ({NAMES[low]})",
                     "met" if v[low] >= 0.95 else "not met"])
        same = {x["label"]: x for x in pooled_effort(mine) if x["total_ef"] == 100}
        a, b = same["keyward_1.5"], same["per_role"]
        rows.append([f"O4 accuracy at equal search effort, {kind}", "within 0.01 of one index per role, both with a total EF of 100",
                     f"KeyWard {a['recall']:.3f} (EF spent {a['spent_ef']:.0f}), one index per role {b['recall']:.3f} (EF spent {b['spent_ef']:.0f})",
                     "met" if a["recall"] >= b["recall"] - 0.01 else "not met"])
    if changes and crash:
        one = [r for x in changes for r in x["rows"] if r["way"] == "transaction" and r["layout"] == "keyward" and not r["fault"]]
        late, total = sum(r["returned_after_removal"] for r in one), sum(r["searches_after_removal"] for r in one)
        control = sum(r["returned_after_removal"] for x in changes for r in x["rows"] if r["fault"])
        t, steps = crash["totals"]
        ok = late == 0 and t["wrong_documents"] == 0 and t["half"] == 0 and control > 0 and steps["half"] > 0
        rows.append(["O5 integrity (one transaction per change)", "nothing returned after an acknowledged removal (the control with a fault must show some); every document "
                     "in place after a crash and no change half-finished (step by step must show some)",
                     f"{late} of {total:,} searches, control {control:,}; {t['wrong_documents']} wrong documents and {t['half']} half-finished "
                     f"changes in {t['crashes']} crashes, step by step {steps['half']} in {steps['crashes']}",
                     "met" if ok else "not met"])
    else:
        rows.append(["O5 integrity", "see docs/protocol.md", "E6 is not finished", "not tested"])
    fidelity = rep.raw("e0_fidelity")
    if fidelity:
        tree = next(r for r in fidelity[0]["ratios"] if r["policy"] == "tree")
        rows.insert(0, ["E0 our tree generator", "copies per document within 15% of the published 3.5", f"{tree['ours']:.2f}",
                        "yes" if abs(tree["ours"] / tree["published"] - 1) <= 0.15 else "no"])
    if main:
        v = {m: np.mean(x) for m, x in collect([r for r in main if r["policy"] == "tree"], "threads", "p95").items()}
        if v:
            rows.insert(0, ["E0 our HoneyBee behaves as published", "faster than the shared filtered index on the tree policy",
                            f"p95 {v['honeybee']:.2f} ms against {v['shared']:.2f} ms", "yes" if v["honeybee"] < v["shared"] else "no"])
    rep.table("objectives", "Objectives fixed before the final runs", ["objective", "target", "measured", "result"], rows)
    return rows


def build(mode):
    rep = Report(mode)
    main, small = rep.raw("e1_*_s*"), rep.raw("e3_tree_*")
    one = {n: (rep.raw(n) or [None])[0] for n in ("e0_fidelity", "e6_crash")}
    e5, changes = rep.raw("e5_security_s*"), rep.raw("e6_changes_s*")
    if one["e0_fidelity"]:
        rep.table("e0_ratios", "Copies per document with one index per role, our generators without the 5% extra shares, mean and SD "
                  "over 3 seeds", ["policy", "published (HoneyBee, Table 1)", "our generator", "SD"],
                  [[r["policy"], r["published"], f"{r['ours']:.2f}", f"{r['sd']:.2f}"] for r in one["e0_fidelity"]["ratios"]])
    if main:
        for kind in sorted({r["policy"] for r in main}):
            comparison(rep, [r for r in main if r["policy"] == kind], f"e1_{kind}", f"{kind} policy, {main[0]['documents']:,} documents")
        paired(rep, main)
        by_rights(rep, main)
        mixed(rep, main)
        rep.table("e1_equal_effort", "Accuracy with the same total search effort: each key a role searches gets the total divided by "
                  "the number of keys, rounded, at least 1, so the EF spent can be slightly above or below the total (marked where above)",
                  ["policy", "total EF allowed", "method", "EF really spent", "recall@10"],
                  [[kind, x["total_ef"], NAMES[x["label"]], f"{x['spent_ef']:.0f}" + (" (more than allowed)" if x["spent_ef"] > x["total_ef"] + 0.5 else ""),
                    f"{x['recall']:.3f}"]
                   for kind in sorted({r["policy"] for r in main}) for x in pooled_effort([r for r in main if r["policy"] == kind])])
        main_figures(rep, main)
        curve_figure(rep, main)
        for m in MODES:
            scale_figure(rep, main, small, m)
    for docs in sorted({r["documents"] for r in small}):
        comparison(rep, [r for r in small if r["documents"] == docs], f"e3_{docs}", f"tree policy, {docs:,} documents")
    rand = rep.raw("e4_uniform_*")
    if rand:
        comparison(rep, rand, "e4_uniform", f"random permissions, {rand[0]['documents']:,} documents")
        fig, axes = plt.subplots(1, 2, figsize=(7.1, 1.7))
        bars(axes[0], collect(rand, "threads", "p95"), "95th percentile search time (ms)")
        bars(axes[1], collect(rand, "threads", "copies"), "Copies per document")
        fig.tight_layout()
        rep.figure(fig, "e4_random")
    if rep.raw("e2_budget_*"):
        budget_figure(rep, rep.raw("e2_budget_*"), small)
    if e5:
        security(rep, e5)
    if changes:
        rows = []
        for label in [r["label"] for r in changes[0]["rows"]]:
            mine = [r for x in changes for r in x["rows"] if r["label"] == label]
            rows.append([label] + [f"{sum(r[f] for r in mine):,}" for f in ("changes", "searches_after_removal", "returned_after_removal",
                                                                            "searches_by_keeper", "missed", "doubled")] +
                        [spread([r[f] for r in mine], d) for f, d in (("commands_per_change", 1), ("change_p50_ms", 2), ("search_p50_ms", 2))])
        rep.table("e6_changes", f"Permission changes while others search, {changes[0]['documents']:,} documents, tree policy, sums over "
                  f"{len(changes)} seed(s)", ["change, search", "changes", "searches after a removal", "returned after removal",
                  "searches by a role that keeps access", "missed", "doubled", "commands per change", "change p50 (ms)", "search p50 (ms)"], rows)
    if one["e6_crash"]:
        rep.table("e6_crash", "Server killed during permission changes", ["permission change", "crashes", "acknowledged changes", "wrong documents",
                  "crashes with a change of several commands in flight", "half-finished", "found old", "found new", "restart (s)", "change p50, written to disk first (ms)"],
                  [[t["way"], t["crashes"], t["acknowledged"], t["wrong_documents"], t.get("several_commands", "-"), t["half"], t["old"], t["new"], f"{t['recovery_s']:.2f}",
                    f"{t['change_p50_ms']:.2f}"]
                   for t in one["e6_crash"]["totals"]])
    if rep.raw("e6_disk"):
        rep.table("e6_disk", f"Disk space, {rep.raw('e6_disk')[0]['documents']:,} documents, tree policy",
                  ["method", "copies", "append-only file (MB)", "snapshot (MB)"],
                  [[NAMES[r["label"]], f"{r['copies']:.2f}", f"{r['append_only_mb']:.1f}", f"{r['snapshot_mb']:.1f}"] for r in rep.raw("e6_disk")[0]["rows"]])
    if rep.raw("e8_ablation_b*"):
        ablation(rep, rep.raw("e8_ablation_b*"))
    say(f"Objectives of docs/protocol.md, {mode} run" + (" (a small test: only the full run counts)" if mode != "full" else ""))
    say(f"  seeds finished: E1 tree {sum(r['policy'] == 'tree' for r in main)}, E1 ERBAC {sum(r['policy'] == 'erbac' for r in main)}, "
        f"E5 {len(e5)}, E6a {len(changes)}")
    for name, target, measured, result in objectives(rep, main, e5, changes, one["e6_crash"]):
        say(f"  {result.upper():10s} {name}: {measured}  [target: {target}]")
    if rep.ignored:
        say(f"not used, because they were made with other settings: {', '.join(sorted(rep.ignored))}")
    files, total = rep.checksums()
    say(f"{len(rep.made)} tables and figures written to results/{mode}, made from {files} raw files")
    say(f"SHA-256 over all raw files: {total}")
