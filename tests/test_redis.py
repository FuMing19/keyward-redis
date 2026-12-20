"""Logins, searches and permission changes, checked on the real database."""
import os

import numpy as np
import pytest
import redis

from keyward import layouts
from keyward.metrics import Truth
from keyward.rbac import make_policy
from keyward.changes import misplaced, stored
from keyward.store import Session, Store, change, change_commands, change_permission, merge, refused, repair, role_filter, vsim

ADDRESS = (os.environ.get("REDIS_HOST", "redis"), int(os.environ.get("REDIS_PORT", "6379")))
COST = (0.1, 0.01, 0.3)
N, DIM, K = 400, 16, 10


@pytest.fixture(scope="module")
def store():
    s = Store(ADDRESS, os.environ.get("KEYWARD_ADMIN_PASSWORD", "local-test-only"))
    s.clear()
    yield s
    s.clear()


@pytest.fixture(scope="module")
def world():
    rng = np.random.default_rng(1)
    vectors = rng.normal(size=(N, DIM)).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors, make_policy("tree", N, n_roles=20, shares=0.1, seed=1)


def search(store, lay, logins, role, query, use_filter=True):
    s = store.session(logins[role])
    flt = role_filter(role) if use_filter and lay.needs_filter[role] else None
    replies = s.call(*[vsim(k, query, K, 400, flt, 10 ** 6 if flt else None) for k in lay.routes[role]])
    s.close()
    return merge(replies, K)


@pytest.mark.parametrize("method", ["shared", "per_role", "classes", "honeybee", "sieve", "keyward"])
def test_role_gets_its_exact_best_documents(store, world, method):
    vectors, policy = world
    make = {"honeybee": lambda: layouts.honeybee(policy, 1.5), "sieve": lambda: layouts.sieve(policy, 1.5),
            "keyward": lambda: layouts.keyward(policy, 1.2, COST)}
    lay = make[method]() if method in make else getattr(layouts, method)(policy)
    store.load(lay, vectors, policy.masks, workers=2)
    logins = store.grant(lay)
    roles = np.arange(policy.n_roles)
    queries = vectors[roles] + 0.1
    truth = Truth(vectors, queries, roles, policy.allowed(), K)
    for i, role in enumerate(roles):
        found = search(store, lay, logins, role, queries[i].tobytes())
        assert truth.forbidden(i, found) == 0
        assert truth.recall(i, found) >= 0.9


def test_login_cannot_leave_its_keys(store, world):
    vectors, policy = world
    lay = layouts.keyward(policy, 1.2, COST, name="fence")
    store.load(lay, vectors, policy.masks, workers=2)
    logins = store.grant(lay)
    query = vectors[0].tobytes()
    for role in range(policy.n_roles):
        s = store.session(logins[role])
        foreign = [k for k in lay.docs if k not in lay.opens[role]]
        assert foreign and all(refused(r) for r in s.call(*[vsim(k, query, K, 50) for k in foreign]))
        mine = lay.opens[role][0]
        for command in (["VREM", mine, "1"], ["VEMB", mine, "1"], ["DEL", mine], ["KEYS", "*"], ["ACL", "LIST"]):
            assert refused(s.call(command)[0])
        s.call(["RESET"])
        assert refused(s.call(vsim(foreign[0], query, K, 50))[0])
        s.close()


def test_default_user_is_off(store):
    s = Session(ADDRESS)
    assert isinstance(s.call(["PING"])[0], Exception)
    s.close()


def test_permission_change_takes_effect_at_once(store, world):
    vectors, policy = world
    lay = layouts.keyward(policy, 1.2, COST, name="moves")
    store.load(lay, vectors, policy.masks, workers=2)
    logins = store.grant(lay)
    doc = next(d for d in range(N) if policy.masks[d].bit_count() >= 3)
    old = policy.masks[doc]
    role = old.bit_length() - 1
    new = old & ~(1 << role)

    def sees(r):
        s = store.session(logins[r])
        replies = s.call(*[vsim(k, vectors[doc].tobytes(), K, 400) for k in lay.opens[r]])
        s.close()
        return doc in merge(replies, K)
    others = [r for r in range(policy.n_roles) if new >> r & 1]
    assert sees(role) and all(sees(r) for r in others)
    change(store.admin, change_commands(lay, doc, vectors[doc].tobytes(), old, new))
    assert not sees(role) and all(sees(r) for r in others)
    change(store.admin, change_commands(lay, doc, vectors[doc].tobytes(), new, old))
    assert sees(role)


def test_without_key_rules_the_fence_is_gone(store, world):
    """The control: the same layout leaks when Redis is not told which keys belong to which role."""
    vectors, policy = world
    lay = layouts.keyward(policy, 1.2, COST, name="open")
    store.load(lay, vectors, policy.masks, workers=2)
    s = store.session(store.grant(lay, key_rules=False)[0])
    foreign = [k for k in lay.docs if k not in lay.opens[0]]
    found = {int(e) for r in s.call(*[vsim(k, vectors[0].tobytes(), K, 50) for k in foreign]) for e in r[::2]}
    s.close()
    assert any(not policy.allowed()[0, d] for d in found)


def test_half_finished_change_is_noticed_and_repaired(store, world):
    vectors, policy = world
    store.clear()
    lay = layouts.keyward(policy, 1.2, COST, name="broken")
    store.load(lay, vectors, policy.masks, workers=2)
    masks = list(policy.masks)
    doc = next(d for d in range(N) if masks[d].bit_count() == 2)
    old, new = masks[doc], masks[doc] | 1 << next(r for r in range(policy.n_roles) if not masks[doc] >> r & 1)
    target = next(k for k in lay.place(new) if k not in lay.place(old))
    store.admin.one("RENAME", target, "kept")               # a value of another type makes one command fail
    store.admin.one("SET", target, "x")
    with pytest.raises(redis.ResponseError):                # the repair cannot work either while the key is broken
        change_permission(store.admin, lay, doc, vectors[doc].tobytes(), old, new)
    store.admin.one("DEL", target)
    store.admin.one("RENAME", "kept", target)
    masks[doc] = new
    assert misplaced(lay, masks, stored(store.admin)) == {doc}
    repair(store.admin, lay, doc, vectors[doc].tobytes(), new, lay.place(old))
    assert misplaced(lay, masks, stored(store.admin)) == set()


def test_planted_document_is_found(store, world):
    """The placement check of the crash test must see a document that sits in a foreign key."""
    vectors, policy = world
    store.clear()
    lay = layouts.keyward(policy, 1.2, COST, name="planted")
    store.load(lay, vectors, policy.masks, workers=2)
    assert misplaced(lay, policy.masks, stored(store.admin)) == set()
    key, doc = next((k, d) for k in lay.docs for d in range(N) if k not in lay.place(policy.masks[d]))
    store.admin.one("VADD", key, "FP32", vectors[doc].tobytes(), str(doc), "NOQUANT")
    assert misplaced(lay, policy.masks, stored(store.admin)) == {doc}
