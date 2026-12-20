"""Linearizable HTTP operations backed by a durable, replayable command journal."""
from base64 import b64decode, b64encode
from hashlib import sha256
import json
import os
import re
import sqlite3
import threading
from urllib.parse import parse_qs, unquote
import zlib

import validation as check
from validation import Problem, conflict, known, require
from fleet import Fleet


ROUTES = [
    ("GET", r"/deployments/([^/]+)", "deployment", ("team", "ops")),
    ("GET", r"/advisories/([^/]+)", "advisory", ("ops",)),
    ("GET", r"/exposures", "exposures", ("team", "ops")),
    ("GET", r"/summary", "summary", ("ops",)),
    ("POST", r"/advisories/([^/]+)/exploited", "exploited", ("feed",)),
    ("POST", r"/deployments/([^/]+)/scans", "scans", ("scanner",)),
    ("POST", r"/deployments/([^/]+)/changes", "changes", ("ops",)),
    ("POST", r"/tokens", "tokens", ("ops",)),
    ("POST", r"/plans", "plans", ("ops",)),
    ("POST", r"/releases", "releases", ("feed",)),
    ("POST", r"/advisories", "advisories", ("feed",)),
]


def route(method, path, role):
    for verb, pattern, action, roles in ROUTES:
        if verb == method and (match := re.fullmatch(pattern, path)):
            if role not in roles:
                raise Problem(403, "forbidden")
            return action, match.group(1) if match.groups() else None
    raise Problem(404, "not_found")


def encode(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True).encode()


def reply(status, value):
    # Freeze response bytes while holding the lock, before any future mutation.
    return status, encode(value)


def signature(status, payload):
    return [status, sha256(payload).hexdigest()]


class Projection:
    def __init__(self, initial=None):
        self.fleet = Fleet(initial)
        self.retries = {}

    def execute(self, caller, path, key, raw):
        action, name = route("POST", path, caller[0])
        entry = caller, key
        prior = self.retries.get(entry)
        fingerprint = None
        try:
            self.fleet.check_path(action, name, caller[1])
            require(key is not None and 1 <= len(key) <= 200)
            body = check.decode(raw)
            check.mutation(action, body)
            fingerprint = sha256(encode(body)).digest()
            if prior is not None:
                conflict(prior[:2] != (path, fingerprint), "idempotency_key_reuse")
                return prior[2], False
            result = reply(*self.fleet.write(action, name, body))
        except Problem as error:
            result = reply(*error.response())
        if prior is not None or not key or len(key) > 200:
            return result, False
        # A refused unknown advisory may exist by the time the request is retried.
        if fingerprint is None:
            try:
                fingerprint = sha256(encode(check.decode(raw))).digest()
            except (Problem, RecursionError):
                fingerprint = sha256(raw).digest()
        self.retries[entry] = path, fingerprint, result
        return result, True


def restore(records):
    iterator = iter(records)
    initial = next(iterator, None)
    if initial is None:
        return Projection()
    body = check.decode(initial)
    check.reset(body)
    state = Projection(body)
    for record in iterator:
        header, raw = record.split(b"\n", 1)
        role, team, path, key, expected = check.decode(header)
        caller = role, team
        require(caller in state.fleet.tokens and type(path) is str and type(key) is str)
        response, fresh = state.execute(caller, path, key, raw)
        require(fresh and signature(*response) == expected)
    return state


class Service:
    def __init__(self, filename):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(filename, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        # WAL commits survive process/container kills. The host can flush them
        # together at checkpoint instead of serializing 50 concurrent fsyncs.
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("PRAGMA wal_autocheckpoint=8192")
        self.db.execute("CREATE TABLE IF NOT EXISTS journal (seq INTEGER PRIMARY KEY, data BLOB)")
        self.state = restore(self.records())

    def records(self):
        for row in self.db.execute("SELECT data FROM journal ORDER BY seq"):
            yield row[0]

    def replace(self, records):
        candidate = restore(records)
        with self.db:
            self.db.execute("DELETE FROM journal")
            self.db.executemany("INSERT INTO journal(data) VALUES (?)", ((r,) for r in records))
        self.state = candidate
        return 204, b""

    def export(self):
        # Length framing keeps even malformed request bytes round-trippable.
        data = bytearray()
        for row in self.records():
            data.extend(len(row).to_bytes(8, "big"))
            data.extend(row)
        archive = zlib.compress(data, level=1)
        return reply(200, {"format": "exposure-1", "journal": b64encode(archive).decode(),
                           "sha256": sha256(archive).hexdigest()})

    def load(self, raw):
        doc = check.decode(raw)
        check.fields(doc, "format journal sha256")
        require(doc["format"] == "exposure-1" and type(doc["journal"]) is str)
        try:
            archive = b64decode(doc["journal"], validate=True)
            require(sha256(archive).hexdigest() == doc["sha256"])
            require(b64encode(archive).decode() == doc["journal"])
            decoder = zlib.decompressobj()
            data = decoder.decompress(archive, 512 * 1024 * 1024)
            require(decoder.eof and not decoder.unused_data)
            records = []
            offset = 0
            while offset < len(data):
                size = int.from_bytes(data[offset:offset+8], "big")
                offset += 8
                require(0 < size <= len(data) - offset)
                records.append(data[offset:offset+size])
                offset += size
            return self.replace(records)
        except (Problem, ValueError, TypeError, IndexError, KeyError, zlib.error, RecursionError):
            raise Problem(422, "validation_failed") from None

    def request(self, method, target, auth=None, key=None, raw=b""):
        with self.lock:
            try:
                return self.dispatch(method, target, auth, key, raw)
            except Problem as error:
                return reply(*error.response())

    def dispatch(self, method, target, auth, key, raw):
        path, _, query = target.partition("?")
        path = unquote(path)
        if method == "GET" and path == "/health":
            return reply(200, {"status": "ok"})
        if method == "GET" and path == "/_test/export":
            return self.export()
        if method == "POST" and path == "/_test/reset":
            body = check.decode(raw)
            check.reset(body)
            return self.replace([encode(body)])
        if method == "POST" and path == "/_test/import":
            return self.load(raw)
        fleet = self.state.fleet
        scheme, _, value = (auth or "").partition(" ")
        caller = fleet.callers.get(value)
        if scheme.lower() != "bearer" or caller is None:
            raise Problem(401, "unauthenticated")
        if method == "POST":
            result, fresh = self.state.execute(caller, path, key, raw)
            if fresh:
                header = encode([*caller, path, key, signature(*result)])
                try:
                    with self.db:
                        self.db.execute("INSERT INTO journal(data) VALUES (?)", (header + b"\n" + raw,))
                except sqlite3.Error:
                    # No other request can observe a write if persistence fails.
                    os._exit(1)
            return result
        action, name = route(method, path, caller[0])
        fleet.check_path(action, name, caller[1])
        if action == "deployment":
            return reply(200, {"deployment": fleet.deployments[name]})
        if action == "advisory":
            return reply(200, {"advisory": fleet.advisories[name]})
        if action == "exposures":
            return reply(200, fleet.exposures(caller[1], parse_qs(query, keep_blank_values=True)))
        return reply(200, fleet.totals())
