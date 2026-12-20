"""Who may read what.

A policy gives every document the set of roles that may read it. The set is stored as a
Python integer used as a bit mask: bit r is 1 when role r may read the document.

The three generators follow the description in the HoneyBee paper (SIGMOD 2026):
  tree     roles form a tree; a role reads its own documents and those of all its ancestors
  erbac    40 functional roles hold documents; each of 100 business roles combines 1 to 3 of them
  uniform  every role gets a random set of documents, with no structure
Documents that no role can read are dropped and redrawn, so every document is searchable.
`shares` adds ad-hoc exceptions: that fraction of documents is shared with 1 or 2 more roles.
"""
from dataclasses import dataclass, field

import numpy as np


def bits(mask):
    """Role numbers in a mask, smallest first."""
    out = []
    while mask:
        low = mask & -mask
        out.append(low.bit_length() - 1)
        mask ^= low
    return out


def to_mask(roles):
    mask = 0
    for r in roles:
        mask |= 1 << int(r)
    return mask


@dataclass
class Policy:
    kind: str
    n_roles: int
    masks: list
    _classes: dict = field(default=None, repr=False)

    @property
    def n_docs(self):
        return len(self.masks)

    def classes(self):
        """Access classes: role set -> the documents that have exactly this role set."""
        if self._classes is None:
            groups = {}
            for doc, mask in enumerate(self.masks):
                groups.setdefault(mask, []).append(doc)
            self._classes = {m: np.array(d) for m, d in groups.items()}
        return self._classes

    def allowed(self):
        """Matrix [role, document] that is True when the role may read the document."""
        table = np.zeros((self.n_roles, self.n_docs), bool)
        for mask, docs in self.classes().items():
            for r in bits(mask):
                table[r, docs] = True
        return table

    def role_copies(self):
        """Copies per document if every role had its own index."""
        return sum(m.bit_count() for m in self.masks) / self.n_docs


def _rows_to_masks(rows):
    packed = np.packbits(rows, axis=1, bitorder="little")
    return [int.from_bytes(p.tobytes(), "little") for p in packed]


def tree_parents(n_roles, children=4):
    """Parent of every role, filled level by level. The paper gives 3 to 4 children per role; with 4 the
    copies per document come closest to the number it reports."""
    return [-1] + [(r - 1) // children for r in range(1, n_roles)]


def make_policy(kind, n_docs, n_roles=100, shares=0.05, seed=1):
    rng = np.random.default_rng([2102, seed])
    if kind == "tree":
        parent = tree_parents(n_roles)
        reach = [1 << r for r in range(n_roles)]
        for r in range(n_roles - 1, 0, -1):
            reach[parent[r]] |= reach[r]
        owner = rng.permutation(np.arange(n_docs) % n_roles)
        masks = [reach[o] for o in owner]
    elif kind in ("erbac", "uniform"):
        if kind == "erbac":
            share = rng.uniform(0, 1 / 25, 40)
            member = np.zeros((40, n_roles), bool)
            for role in range(n_roles):
                member[rng.choice(40, rng.integers(1, 4), replace=False), role] = True
        else:
            share, member = rng.uniform(0, 5 / n_roles, n_roles), None
        masks = []
        while len(masks) < n_docs:
            rows = rng.random((50_000, len(share))) < share
            if member is not None:
                rows = (rows.astype(np.float32) @ member.astype(np.float32)) > 0
            masks += _rows_to_masks(rows[rows.any(axis=1)])
        masks = masks[:n_docs]
    else:
        raise ValueError(kind)
    for doc in np.where(rng.random(n_docs) < shares)[0]:
        masks[doc] |= to_mask(rng.choice(n_roles, rng.integers(1, 3), replace=False))
    return Policy(kind, n_roles, masks)
