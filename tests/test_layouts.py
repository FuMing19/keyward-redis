"""Placement rules, checked without a database."""
import numpy as np
import pytest

from keyward import layouts
from keyward.layouts import honeybee_partitions
from keyward.planner import greedy_cover, writes_per_change
from keyward.rbac import Policy, bits, make_policy, to_mask

COST = (0.1, 0.01, 0.3)
POLICIES = [(kind, seed) for kind in ("tree", "erbac", "uniform") for seed in (1, 2)]


def all_methods(policy):
    yield layouts.shared(policy)
    yield layouts.per_role(policy)
    yield layouts.classes(policy)
    for budget in (1.1, 1.5, 2.5):
        yield layouts.honeybee(policy, budget)
        yield layouts.sieve(policy, budget)
        yield layouts.keyward(policy, budget, COST)
        yield layouts.keyward(policy, budget, COST, use_cover=False)


@pytest.mark.parametrize("kind,seed", POLICIES)
def test_every_role_reaches_exactly_its_documents(kind, seed):
    policy = make_policy(kind, 600, n_roles=30, shares=0.1, seed=seed)
    allowed = policy.allowed()
    for lay in all_methods(policy):
        for role in range(policy.n_roles):
            reached = {int(d) for key in lay.routes[role] for d in lay.docs[key]}
            readable = set(np.where(allowed[role])[0].tolist())
            assert readable <= reached, (lay.name, role, "a readable document cannot be found")
            if not lay.needs_filter[role]:
                assert reached == readable, (lay.name, role, "a forbidden document is within reach")


@pytest.mark.parametrize("kind,seed", POLICIES)
def test_keyward_is_pure_and_never_needs_a_filter(kind, seed):
    policy = make_policy(kind, 600, n_roles=30, shares=0.1, seed=seed)
    allowed = policy.allowed()
    for budget in (1.05, 1.5, 3.0):
        lay = layouts.keyward(policy, budget, COST)
        assert not any(lay.needs_filter)
        for role, keys in enumerate(lay.opens):
            for key in keys:
                for d in lay.docs.get(key, ()):
                    assert allowed[role, d]


def test_keyward_stays_within_the_budget_when_it_says_so():
    policy = make_policy("tree", 5000, seed=1)
    for budget in (1.1, 1.5, 2.0):
        lay = layouts.keyward(policy, budget, COST)
        assert lay.info["reached_budget"] and lay.copies(policy.n_docs) <= budget + 1e-9


def test_a_new_role_set_is_always_placed_in_keys_its_roles_can_open():
    policy = make_policy("erbac", 2000, seed=3)
    lay = layouts.keyward(policy, 1.5, COST)
    rng = np.random.default_rng(0)
    for _ in range(300):
        mask = to_mask(rng.choice(policy.n_roles, rng.integers(1, 12), replace=False))
        keys = lay.place(mask)
        openers = {r for r in range(policy.n_roles) if set(lay.opens[r]) & set(keys)}
        assert openers == set(bits(mask))


def test_greedy_cover_uses_only_role_sets_inside_the_target():
    shared = [to_mask([0, 1, 2]), to_mask([2, 3]), to_mask([3, 4, 5])]
    cover = greedy_cover(to_mask([0, 1, 2, 3]), shared)
    assert cover == (to_mask([0, 1, 2]), to_mask([3]))


def test_honeybee_matches_the_hand_worked_cases():
    one = Policy("hand", 3, [0b011] * 6 + [0b100] * 6)
    two = Policy("hand", 2, [0b01] * 4 + [0b11] * 4 + [0b10] * 4)
    assert sorted(map(sorted, honeybee_partitions(one, 1.5))) == [[0, 1], [2]]
    assert sorted(map(sorted, honeybee_partitions(two, 1.5))) == [[0], [1]]
    assert sorted(map(sorted, honeybee_partitions(two, 1.2))) == [[0, 1]]
    three = Policy("hand", 3, [0b001] * 4 + [0b010] * 6 + [0b100] * 8)
    assert sorted(map(sorted, honeybee_partitions(three, 1.5))) == [[0], [1], [2]]


def test_keyward_matches_the_hand_worked_case():
    policy = Policy("hand", 3, [0b011] * 6 + [0b111] * 3 + [0b100] + [0b001] * 2)
    lay = layouts.keyward(policy, 1.5, (0.1, 0.01, 0.3), name="k")
    assert {k: len(d) for k, d in lay.docs.items()} == {"k:s0": 9, "k:r0": 2, "k:r2": 4}
    assert lay.copies(policy.n_docs) == 1.25
    assert [sorted(keys) for keys in lay.routes] == [["k:r0", "k:s0"], ["k:s0"], ["k:r2"]]
    assert set(lay.place(0b001)) ^ set(lay.place(0b011)) == {"k:s0", "k:r0"}      # B loses a document: 2 commands
    assert set(lay.place(0b111)) ^ set(lay.place(0b011)) == {"k:r2"}              # C gets a document: 1 command


def test_change_weights_lower_the_writes_of_documents_that_change_often():
    assert writes_per_change(0b1111, [1, 2, 4, 8]) == 1.0       # own keys only: one write either way
    assert writes_per_change(0b1111, [0b1111]) == 2.5           # one shared key: 1 to grant, 4 to remove
    policy = Policy("hand", 4, [0b0011] * 10 + [0b1100] * 10)     # A and B share 10 documents, C and D another 10
    equal = np.full(4, 0.25)
    plain = layouts.keyward(policy, 1.5, COST, equal, name="k")
    aware = layouts.keyward(policy, 1.5, COST, equal, change_weight={0b0011: 1.0}, changes_per_query=1, name="k")
    assert sorted(plain.docs) == ["k:r2", "k:r3", "k:s0"]       # one shared key is enough: it goes to A and B
    assert sorted(aware.docs) == ["k:r0", "k:r1", "k:s0"]       # A and B change often, so C and D share instead


def test_baselines_respect_the_budget():
    for kind in ("tree", "erbac", "uniform"):
        policy = make_policy(kind, 5000, seed=2)
        assert layouts.honeybee(policy, 1.5).copies(5000) <= 1.5 * 1.06 + 1e-9
        assert layouts.sieve(policy, 1.5).copies(5000) <= 1.5 + 1e-9
