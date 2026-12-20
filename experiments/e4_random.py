"""E4a. Random permissions without any structure: the case where KeyWard is expected to lose.

One index per access class is left out: almost every document has a role set of its own here, so a
search would have to visit over a thousand keys."""
from .common import one_by_one
from .e1_main import run_cell


def run(run):
    cells = [(f"e4_uniform_s{seed}", seed) for seed in run.s["seeds"]]
    one_by_one(run, [(n, lambda n=n, s=s: run_cell(run, n, "uniform", run.s["random_docs"], s, with_classes=False)) for n, s in cells])
