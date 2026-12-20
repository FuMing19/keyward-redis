"""E3. Growing collections (tree policy). The largest size and the client test are part of E1."""
from .common import one_by_one
from .e1_main import run_cell


def run(run):
    cells = [(f"e3_tree_{docs}_s{seed}", docs, seed) for seed in run.s["seeds"] for docs in run.s["scale_docs"]]
    one_by_one(run, [(n, lambda n=n, d=d, s=s: run_cell(run, n, "tree", d, s, with_classes=False)) for n, d, s in cells])
