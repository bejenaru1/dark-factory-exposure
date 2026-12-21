"""Black-box integration tests. Run only on a disposable instance (resets all data)."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from itertools import count
import json
import os
import unittest

SEQ = count()
BASE = dict(teams=[dict(team_id="X", token="x"), dict(team_id="Y", token="y")],
            deployments=[dict(deployment_id=d, team_id=t, criticality=3, windows=[0, 3])
                         for d, t in (("d", "X"), ("e", "Y"))],
            feed_token="f", scanner_token="s", ops_token="o")


def request(path, data=None, token="o", key="auto"):
    conn = HTTPConnection("127.0.0.1", int(os.getenv("PORT", "8080")), timeout=10)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if key:
        headers["Idempotency-Key"] = str(next(SEQ)) if key == "auto" else key
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    try:
        conn.request("GET" if data is None else "POST", path,
                     None if data is None else raw, headers)
        res = conn.getresponse()
        return res.status, json.loads(res.read() or b"null")
    finally:
        conn.close()


def package(v="1.9.0", p="pkg"):
    return dict(package=p, version=v)


def advisory(a="A", severity=90, day=0, fixed="1.10.0"):
    return dict(day=day, advisory_id=a, package="pkg", severity=severity, likelihood=1000,
                ranges=[dict(introduced="1.9.0", fixed=fixed)])


class API(unittest.TestCase):
    def call(self, status, *args, **kwargs):
        code, result = request(*args, **kwargs)
        self.assertEqual(code, status, (args, result))
        return result

    def err(self, status, error, *args, **kwargs):
        body = self.call(status, *args, **kwargs)
        self.assertEqual(body["error"]["code"], error)
        self.assertTrue(body["error"]["message"])

    def setUp(self):
        self.call(204, "/_test/reset", BASE, None)

    def releases(self, *versions):
        for v in versions:
            self.call(201, "/releases", dict(day=0, **package(v)), "f")

    def scan(self, day=0, v="1.9.0", dep="d", key="auto"):
        return self.call(200, f"/deployments/{dep}/scans",
                         dict(day=day, packages=[package(v)] if v else []), "s", key)

    def test_order_and_schema(self):
        p = "/deployments/missing/scans"
        self.err(401, "unauthenticated", p, b"{", None, None)
        self.err(403, "forbidden", p, b"{", "o", None)
        self.err(404, "not_found", p, b"{", "s", None)
        self.err(404, "not_found", "/deployments/e", token="x")
        self.err(403, "forbidden", "/summary", token="x")
        self.assertIsNone(self.call(200, "/deployments/d", token="x")["deployment"]["last_scan_day"])
        for bad in [b"{", b'{"day":NaN}', [], True, {"day": 0}, {"day": 0, "windows": []},
                    {"day": 0, "windows": [1, 1]}, {"day": 0, "windows": [True]},
                    {"day": 0, "criticality": 6}, {"day": -1, "windows": [0]},
                    {"day": 0, "windows": [1], "extra": False}]:
            self.err(422, "validation_failed", "/deployments/d/changes", bad)
        for v in ["1.0", "1.0.1\n", "1.00.0", "1000000000.1.1", "+0.0.0", "0.0.٠", [], None]:
            self.call(422, "/releases", dict(day=0, **package(v)), "f")
        for span in [{"introduced": None}, {"introduced": "1.0.0", "fixed": "1.0.0"},
                     {"introduced": None, "fixed": None, "extra": 0}]:
            self.call(422, "/advisories", dict(advisory(), ranges=[span]), "f")
        for key in [None, "z" * 201]:
            self.call(422, "/plans", dict(day=7, slots=0), key=key)
        self.call(201, "/plans", dict(day=7, slots=0), key="z"*200)
        self.err(409, "stale_time", "/deployments/d/scans", dict(day=6, packages=[package()]), "s")
        self.err(409, "already_planned", "/plans", dict(day=7, slots=1))

    def test_atomic_reset_and_retries(self):
        self.call(422, "/_test/reset", dict(BASE, ops_token="f"))
        self.call(422, "/_test/reset", dict(BASE, teams=[]))
        self.call(422, "/_test/reset", dict(BASE, deployments=BASE["deployments"]*2))
        self.call(422, "/_test/reset", dict(BASE, teams=[dict(BASE["teams"][0], wrong=1)]))
        scan = dict(day=0, packages=[package()])
        self.err(409, "unknown_release", "/deployments/d/scans", scan, "s", "key")
        self.call(201, "/releases", dict(day=0, **package()), "f", "key")
        self.err(409, "already_released", "/releases", dict(day=3, **package()), "f")
        self.err(409, "unknown_release", "/deployments/d/scans", scan, "s", "key")
        self.err(409, "idempotency_key_reuse", "/deployments/e/scans", scan, "s", "key")
        self.call(422, "/deployments/d/scans", dict(day=0, packages=[package()]*2), "s")
        self.err(404, "not_found", "/tokens", dict(team_id="missing", token="x1", day=5))
        self.call(422, "/tokens", dict(role="feed", team_id="X", token="x1", day=5))
        self.call(422, "/tokens", dict(role="ops", token="x1", day=5))
        first = self.scan(key="first")
        self.assertEqual(self.call(200, "/tokens", dict(day=5, role="scanner", token="new")),
                         {"token": dict(day=5, role="scanner")})
        self.call(401, "/deployments/d/scans", scan, "s", "first")
        self.err(409, "token_taken", "/tokens", dict(day=6, team_id="Y", token="s"))
        self.call(200, "/deployments/d/changes", dict(day=6, criticality=5))
        self.assertEqual(first, self.call(200, "/deployments/d/scans", dict(packages=[package()], day=0),
                                          "new", "first"))
        self.assertEqual(6, self.call(200, "/summary")["day"])

    def test_lifetimes_and_risk(self):
        self.releases("1.9.0", "1.9.2", "1.10.0")
        self.scan()
        for i, severity in enumerate([90, 89, 69, 39]):
            self.call(201, "/advisories", advisory(str(i), severity, 2), "f")
        self.scan(4, "1.9.2")
        self.call(200, "/advisories/0/exploited", dict(day=5), "f")
        self.err(409, "already_exploited", "/advisories/0/exploited", dict(day=10), "f")
        self.call(200, "/deployments/d/changes", dict(day=9, criticality=5, windows=[3]))
        rows = self.call(200, "/exposures")["exposures"]
        self.assertEqual([r["fix_by"] for r in rows], [9, 32, 92, 182])
        self.assertTrue(all(r["version"] == "1.9.2" and not r["overdue"] for r in rows))
        plan = self.call(201, "/plans", dict(day=10, slots=1000))["plan"]
        self.assertEqual(plan["upgrades"], [dict(deployment_id="d", **package("1.10.0"))])
        self.assertEqual(self.call(200, "/summary"), dict(day=10, open_exposures=4, overdue=1,
                         exploited_open=1, risk=5*(4500+89+69+39)))
        self.scan(10, "1.10.0")
        self.assertEqual(self.call(200, "/summary")["risk"], 0)
        self.scan(11)
        self.assertEqual(self.call(200, "/exposures")["exposures"][0]["fix_by"], 18)
        self.scan(12, None)
        self.assertEqual(self.call(200, "/exposures")["exposures"], [])

    def test_pagination_windows_and_zero_weight(self):
        self.call(201, "/advisories", advisory("B", 0), "f")
        self.call(201, "/advisories", advisory("A", 0), "f")
        self.releases("1.9.0", "1.10.0")
        self.scan(dep="e")
        self.scan()
        page = self.call(200, "/exposures?after=d%2FA&limit=1")
        self.assertTrue(page["has_more"])
        self.assertEqual(page["exposures"][0]["advisory_id"], "B")
        self.assertFalse(self.call(200, "/exposures?after=d/B", token="x")["exposures"])
        self.call(404, "/exposures?deployment_id=d", token="y")
        for q in ["limit=0", "limit=501", "limit=+1", "after=d", "after=d/A/B", "after=/"]:
            self.call(422, "/exposures?" + q)
        for day, expected in [(1, 0), (3, 1), (7, 2)]:
            plan = self.call(201, "/plans", dict(day=day, slots=1 if day == 3 else 9))["plan"]
            self.assertEqual(len(plan["upgrades"]), expected)

    def test_rank_net_risk_and_disjoint_ranges(self):
        self.releases("1.9.0", "1.10.0", "1.11.0", "1.12.0")
        self.scan()
        self.scan(dep="e")
        self.call(200, "/deployments/e/changes", dict(day=0, criticality=5))
        first = advisory("old", 80)
        first["ranges"].append(dict(introduced="1.12.0", fixed=None))
        self.call(201, "/advisories", first, "f")
        other = advisory("new", 100)
        other["ranges"] = [dict(introduced="1.10.0", fixed="1.11.0")]
        self.call(201, "/advisories", other, "f")
        plan = self.call(201, "/plans", dict(day=0, slots=1))["plan"]
        self.assertEqual(plan["upgrades"], [dict(deployment_id="e", **package("1.11.0"))])
        self.scan(1, "1.12.0")
        row = self.call(200, "/exposures", token="x")["exposures"][0]
        self.assertEqual((row["opened_day"], row["fix_by"]), (0, 30))

    def test_rankings_expire_and_invalidate(self):
        self.releases("1.9.0", "1.10.0")
        self.scan()
        self.call(201, "/advisories", advisory(), "f")
        self.scan(7, dep="e")
        self.call(200, "/deployments/e/changes", dict(day=7, criticality=4))
        def chosen(day):
            return self.call(201, "/plans", dict(day=day, slots=1))["plan"]["upgrades"][0]
        self.assertEqual(chosen(7)["deployment_id"], "e")
        self.assertEqual(chosen(14)["deployment_id"], "d")
        self.scan(15, None)
        self.assertEqual(chosen(21)["deployment_id"], "e")

    def test_transfer(self):
        self.releases("1.9.0")
        first = self.call(201, "/advisories", advisory(), "f", "pub")
        self.scan()
        self.call(200, "/advisories/A/exploited", dict(day=1), "f")
        self.call(200, "/tokens", dict(day=2, role="feed", token="f2"))
        self.call(201, "/plans", dict(day=7, slots=1))
        exported = self.call(200, "/_test/export")
        self.call(204, "/_test/reset", BASE)
        self.call(204, "/_test/import", exported)
        for bad in [dict(exported, extra=0), dict(exported, journal="bad"), {}, b"bad"]:
            self.call(422, "/_test/import", bad)
        self.assertEqual(self.call(200, "/summary")["risk"], 2700)
        self.assertEqual(first, self.call(201, "/advisories", advisory(), "f2", "pub"))
        self.assertEqual(1, self.call(200, "/advisories/A")["advisory"]["exploited_day"])
        self.err(409, "already_planned", "/plans", dict(day=7, slots=1))
        self.err(409, "token_taken", "/tokens", dict(day=7, role="feed", token="f"))

    def test_scan_history_and_request_order_after_transfer(self):
        path = "/deployments/d/scans"
        early = dict(day=0, packages=[package(), package("0.0.0", "abc")])
        self.err(409, "unknown_release", path, early, "s", "refused")
        for item in early["packages"]:
            self.call(201, "/releases", dict(day=0, **item), "f")
        first = self.call(200, path, early, "s", "first")
        self.assertEqual(first["deployment"]["packages"], early["packages"][::-1])
        self.call(200, "/deployments/d/changes", dict(day=10, windows=[1], criticality=5))
        latest = self.scan(10, None)
        self.call(200, "/tokens", dict(day=11, role="scanner", token="fresh"))
        doc = self.call(200, "/_test/export")
        self.call(204, "/_test/reset", BASE)
        self.call(204, "/_test/import", doc)
        self.err(409, "unknown_release", path, early, "fresh", "refused")
        self.assertEqual(first, self.call(200, path, early, "fresh", "first"))
        reordered = dict(day=0, packages=early["packages"][::-1])
        self.err(409, "idempotency_key_reuse", path, reordered, "fresh", "first")
        self.assertEqual(latest, self.call(200, "/deployments/d"))
        self.assertEqual(doc, self.call(200, "/_test/export"))

    def test_concurrent(self):
        with ThreadPoolExecutor(50) as pool:
            results = list(pool.map(lambda i: request("/releases", dict(day=0, **package()),
                                                       "f", "same"), range(50)))
            self.assertTrue(all(r == results[0] and r[0] == 201 for r in results))
            plans = list(pool.map(lambda i: request("/plans", dict(day=0, slots=i)), range(50)))
            self.assertEqual([r[0] for r in plans].count(201), 1)
            self.assertEqual([r[0] for r in plans].count(409), 49)


if __name__ == "__main__":
    unittest.main(verbosity=2)
