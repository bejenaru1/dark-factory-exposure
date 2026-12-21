"""Destructive fleet-scale HTTP probe. Run against a disposable test instance."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection, HTTPException
from hashlib import sha256
from itertools import count
from time import perf_counter, sleep
import json
import os
import sys
import threading

port = int(os.getenv("PORT", "8080"))
sequence = count()
local = threading.local()
latencies = []


def call(path, data=None, token="ops", status=200, key=None):
    if not hasattr(local, "conn"):
        local.conn = HTTPConnection("127.0.0.1", port, timeout=15)
    c = local.conn
    start = perf_counter()
    headers = {"Authorization": "Bearer " + token, "Idempotency-Key": key or str(next(sequence)),
               "Content-Type": "application/json"}
    c.request("POST" if data is not None else "GET", path,
              json.dumps(data) if data is not None else None, headers)
    response = c.getresponse()
    value = json.loads(response.read() or b"null")
    elapsed = perf_counter() - start
    assert response.status == status, (path, response.status, value)
    if path in ("/_test/reset", "/_test/import"):
        print(path, round(elapsed, 4), flush=True)
        assert elapsed < 10
    else:
        latencies.append(elapsed)
    return value


def verify():
    assert call("/summary") == dict(day=179, open_exposures=54000, overdue=54000,
                                    exploited_open=0, risk=54000*3*90*5)
    plan = call("/plans", dict(day=179, slots=1000), status=201, key="plan")
    assert len(plan["plan"]["upgrades"]) == 1000
    assert all(item["version"] == "0.0.6" for item in plan["plan"]["upgrades"])
    refused = call("/plans", dict(day=178, slots=1), status=409, key="refused")
    assert refused["error"]["code"] == "already_planned"
    print("plan, refusal and journal fingerprints", *(sha256(json.dumps(obj).encode()).hexdigest()
          for obj in [plan, refused, call("/_test/export")]), flush=True)


def populate():
    teams = [dict(team_id=f"t{i}", token=f"token{i}") for i in range(20)]
    deps = [dict(deployment_id=f"d{i}", team_id=f"t{i%20}", criticality=3,
                 windows=list(range(7))) for i in range(300)]
    call("/_test/reset", dict(teams=teams, deployments=deps, scanner_token="scanner",
                              ops_token="ops", feed_token="feed"), status=204)
    for i in range(100):
        for j in range(30):
            call("/releases", dict(package=f"p{i}", version=f"0.0.{j}", day=0), "feed", 201)
        for j in range(6):
            call("/advisories", dict(package=f"p{i}", advisory_id=f"a{i}-{j}", day=0,
                 severity=90, likelihood=300, ranges=[dict(introduced=None, fixed=f"0.0.{j+1}")]),
                 "feed", 201)
    for i in range(300):
        packages = [dict(package=f"p{(i+j)%100}", version="0.0.0") for j in range(30)]
        call(f"/deployments/d{i}/scans", dict(packages=packages, day=0), "scanner")
    for day in range(179):
        call("/plans", dict(day=day, slots=1000 if "--dense" in sys.argv else 0), status=201)
    call("/plans", dict(day=178, slots=1), status=409, key="refused")
    call("/plans", dict(day=179, slots=1000), status=201, key="plan")
    print("plan", round(latencies[-1], 4))
    call("/exposures?limit=500")
    print("500 exposures", round(latencies[-1], 4))
    verify()
    start = len(latencies)
    with ThreadPoolExecutor(50) as pool:
        list(pool.map(lambda i: call("/plans", dict(day=179, slots=i), status=409), range(50)))
    print("50 writes, max", round(max(latencies[start:]), 4))
    doc = call("/_test/export")
    print("export", round(latencies[-1], 4))
    call("/_test/import", doc, status=204)
    verify()


def wait_ready():
    """Docker can accept a mapped connection before the service starts listening."""
    start = perf_counter()
    deadline = start + 60
    while (remaining := deadline - perf_counter()) > 0:
        conn = HTTPConnection("127.0.0.1", port, timeout=min(remaining, 1))
        try:
            conn.request("GET", "/health")
            response = conn.getresponse()
            payload = response.read()
            if response.status == 200 and payload:
                print("health wait", round(perf_counter()-start, 4))
                return
        except (OSError, HTTPException):
            pass
        finally:
            conn.close()
        sleep(0.05)
    raise TimeoutError("service did not become healthy within 60 seconds")


if __name__ == "__main__":
    wait_ready()
    if "--health" in sys.argv:
        sys.exit(0)
    if "--verify" in sys.argv:
        verify()
    else:
        populate()
    print(len(latencies), "non-reset/import requests. p99, max seconds",
          round(sorted(latencies)[int(len(latencies)*.99)], 4), round(max(latencies), 4))
    assert max(latencies) < 1
