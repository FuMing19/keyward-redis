"""Everything that talks to Redis: logins, loading, searching and changing permissions.

Security settings ("hardened"): the default user is switched off, a named administrator manages the
data, and each role gets its own login that may run only VSIM, only on its own keys."""
import json
import math
import multiprocessing
import os
import secrets
import socket
import struct
import time

import redis

from .rbac import bits

ADMIN = "keyward_admin"
M, EF_BUILD = 16, 200
fork = multiprocessing.get_context("fork")


class Session:
    """One Redis login on one connection."""

    def __init__(self, address, user=None, password=None):
        host, port = address
        self.c = redis.Connection(host=host, port=port, username=user, password=password, protocol=2,
                                  driver_info=None, socket_timeout=600)
        self.c.connect()

    def call(self, *commands):
        """Send commands in one round trip. An error is returned in place of a reply."""
        self.c.send_packed_command(self.c.pack_commands(commands))
        replies = []
        for _ in commands:
            try:
                replies.append(self.c.read_response())
            except (redis.ResponseError, redis.AuthenticationError) as error:
                replies.append(error)
        return replies

    def one(self, *command):
        reply = self.call(command)[0]
        if isinstance(reply, Exception):
            raise reply
        return reply

    def close(self):
        """Close at once, without the minute of waiting that TCP prescribes. The tests with many clients open
        tens of thousands of logins and would otherwise run out of network ports."""
        connection = getattr(self, "c", None)
        sock = connection and connection._sock
        if sock:
            connection._sock = None
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            sock.close()

    __del__ = close


def refused(reply):
    """True when Redis itself said no: no permission, or not logged in. Any other error is not a refusal."""
    return isinstance(reply, (redis.exceptions.NoPermissionError, redis.AuthenticationError))


def vsim(key, query, k, ef, flt=None, filter_ef=None, main_thread=False):
    """The Redis command for one nearest-neighbour search."""
    cmd = ["VSIM", key, "FP32", query, "WITHSCORES", "COUNT", k, "EF", ef]
    if flt:
        cmd += ["FILTER", flt]
        if filter_ef:
            cmd += ["FILTER-EF", filter_ef]
    if main_thread:
        cmd.append("NOTHREAD")
    return cmd


def merge(replies, k):
    """Best k documents over several keys. The same document found under two keys counts once."""
    if len(replies) == 1:
        return [int(e) for e in replies[0][::2]]
    best = {}
    for reply in replies:
        for element, score in zip(reply[::2], reply[1::2]):
            best[element] = float(score)
    return [int(e) for e in sorted(best, key=best.get, reverse=True)[:k]]


def role_filter(role):
    return f"{role} in .roles"


def tag(mask, topic=None):
    """Attributes stored with a document, read by FILTER."""
    t = {"roles": bits(mask)}
    if topic is not None:
        t["topic"] = topic
    return json.dumps(t, separators=(",", ":"))


def vadd(key, doc, vector, attributes=None, cas=False):
    cmd = ["VADD", key, "FP32", vector, str(doc)]
    if cas:
        cmd.append("CAS")
    cmd += ["NOQUANT", "EF", EF_BUILD]
    if attributes:
        cmd += ["SETATTR", attributes]
    return cmd + ["M", M]


class Store:
    def __init__(self, address, password):
        self.address, self.password = address, password
        self.admin = self._login()

    def _login(self):
        """Log in as administrator. The first time, create that user and switch the default user off."""
        try:
            return Session(self.address, ADMIN, self.password)
        except redis.AuthenticationError:
            first = Session(self.address)
            first.one("ACL", "SETUSER", ADMIN, "on", ">" + self.password, "~*", "&*", "+@all")
            first.close()
            admin = Session(self.address, ADMIN, self.password)
            admin.one("ACL", "SETUSER", "default", "off")
            admin.one("ACL", "SAVE")
            return admin

    def memory(self):
        """Bytes of memory Redis uses now."""
        return _info(self.admin.one("INFO", "memory"), "used_memory")

    def cpu(self):
        """Processor seconds used by the Redis server so far."""
        text = self.admin.one("INFO", "cpu")
        return _info(text, "used_cpu_user", float) + _info(text, "used_cpu_sys", float)

    def clear(self):
        self.admin.one("FLUSHALL", "SYNC")
        users = [u for u in _text(self.admin.one("ACL", "USERS")) if u.startswith("role_")]
        if users:
            self.admin.one("ACL", "DELUSER", *users)

    def load(self, layout, vectors, masks, topics=None, workers=8):
        """Store a layout. Returns seconds taken and bytes of memory added."""
        before, start = self.memory(), time.perf_counter()
        items = [(key, int(d)) for key, docs in layout.docs.items() for d in docs]

        def work(part):
            s = Session(self.address, ADMIN, self.password)
            for i in range(part, len(items), workers * 64):
                batch = []
                for key, d in items[i:i + workers * 64:workers]:
                    attributes = None
                    if layout.tagged:
                        attributes = tag(masks[d], None if topics is None else topics[d])
                    elif topics is not None:
                        attributes = json.dumps({"topic": topics[d]})
                    batch.append(vadd(key, d, vectors[d].tobytes(), attributes, cas=workers > 1))
                for reply in s.call(*batch):
                    if reply != 1:
                        raise RuntimeError(f"VADD failed: {type(reply).__name__}: {reply}")
            s.close()
        run_parallel(work, range(workers))
        stored = sum(self.admin.one("VCARD", k) for k in layout.docs)
        if stored != len(items):
            raise RuntimeError(f"{layout.name}: {stored} vectors stored, {len(items)} expected")
        return time.perf_counter() - start, self.memory() - before

    def grant(self, layout, extra_commands=(), key_rules=True):
        """One login per role: it may run VSIM, only on the keys the layout opens for that role.
        key_rules=False leaves the second half out. Only the misuse tests use that, to show what it is for."""
        logins, commands = [], []
        for role, keys in enumerate(layout.opens):
            user, password = f"role_{layout.name}_{role}", secrets.token_hex(12)
            commands.append(["ACL", "SETUSER", user, "reset", "on", ">" + password, "-@all", "+vsim",
                             *("+" + c for c in extra_commands), *(("~" + k for k in keys) if key_rules else ["~*"])])
            logins.append((user, password))
        for reply in self.admin.call(*commands):
            if isinstance(reply, Exception):
                raise reply
        self.admin.one("ACL", "SAVE")
        return logins

    def session(self, login):
        return Session(self.address, *login)


def change_commands(layout, doc, vector, old, new, topic=None):
    """Redis commands that move a document from role set `old` to role set `new`."""
    before, after = set(layout.place(old)), set(layout.place(new))
    attributes = tag(new, topic) if layout.tagged else (json.dumps({"topic": topic}) if topic is not None else None)
    commands = [vadd(k, doc, vector, attributes) for k in sorted(after - before)]
    commands += [["VREM", k, str(doc)] for k in sorted(before - after)]
    if layout.tagged:
        commands += [["VSETATTR", k, str(doc), attributes] for k in sorted(before & after)]
    return commands


def change(session, commands, atomic=True):
    """Run a permission change. Redis has no rollback, so every reply is checked."""
    if atomic:
        replies = session.call(["MULTI"], *commands, ["EXEC"])[-1]
        if isinstance(replies, Exception):
            raise replies
    else:
        replies = [session.call(c)[0] for c in commands]
    failed = [c[:2] for c, r in zip(commands, replies) if r != 1]
    if failed:
        raise RuntimeError(f"permission change incomplete, repair needed: {failed}")
    return len(commands)


def repair(session, layout, doc, vector, mask, suspects, topic=None):
    """Finish a change that failed halfway: put the document into exactly the keys its role set asks for,
    and take it out of every other suspect key. Both steps can be repeated safely."""
    want = layout.place(mask)
    attributes = tag(mask, topic) if layout.tagged else (json.dumps({"topic": topic}) if topic is not None else None)
    commands = [vadd(k, doc, vector, attributes) for k in want]
    commands += [["VREM", k, str(doc)] for k in suspects if k not in want]
    replies = session.call(["MULTI"], *commands, ["EXEC"])[-1]
    for reply in [replies] if isinstance(replies, Exception) else replies:
        if isinstance(reply, Exception):
            raise reply


def change_permission(session, layout, doc, vector, old, new, topic=None):
    """One permission change the way an application should do it: one transaction, every reply checked,
    and a repair when a command failed."""
    try:
        return change(session, change_commands(layout, doc, vector, old, new, topic))
    except RuntimeError:
        repair(session, layout, doc, vector, new, layout.place(old), topic)


def ef_for(layout, key, ef, k):
    scale = layout.ef_scale.get(key)
    return ef if scale is None else max(k, math.ceil(ef * scale))


def run_parallel(work, arguments, results=False):
    """Run work(argument) in separate processes and return their results in order."""
    pipes, processes = [], []

    def body(argument, pipe):
        try:
            pipe.send((True, work(argument)))
        except BaseException as error:                       # report the failure to the parent
            pipe.send((False, f"{type(error).__name__}: {error}"))
        finally:
            pipe.close()
            os._exit(0)
    for argument in arguments:
        ours, theirs = fork.Pipe(duplex=False)
        p = fork.Process(target=body, args=(argument, theirs))
        p.start()
        theirs.close()
        pipes.append(ours)
        processes.append(p)
    out = []
    for pipe in pipes:
        try:
            out.append(pipe.recv())
        except EOFError:
            out.append((False, "worker stopped without a result"))
    for p in processes:
        p.join()
    bad = sorted({r for ok, r in out if not ok})
    if bad:
        raise RuntimeError("; ".join(bad))
    return [r for _, r in out] if results else None


def _text(value):
    return [v.decode() if isinstance(v, bytes) else v for v in value]


def _info(text, field, kind=int):
    text = text.decode() if isinstance(text, bytes) else text
    for line in text.splitlines():
        if line.startswith(field + ":"):
            return kind(line.split(":", 1)[1])
    raise KeyError(field)
