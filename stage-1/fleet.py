"""Fleet projection. Only the journal owner mutates this object, in request order."""
from collections import defaultdict
from bisect import bisect_left, bisect_right
import re

from validation import conflict, identifier, known, require, version


def deadline(start, severity):
    return start + (7 if severity >= 90 else 30 if severity >= 70 else
                    90 if severity >= 40 else 180)


def affected(advisory, installed):
    v = version(installed)
    return any((r["introduced"] is None or version(r["introduced"]) <= v)
               and (r["fixed"] is None or v < version(r["fixed"]))
               for r in advisory["ranges"])


def impact(advisory):
    return advisory["severity"] * (10 if advisory["exploited_day"] is not None else 1)


class Targets:
    """Index the points in release order where a package's advisory set changes."""

    def __init__(self, releases, advisories):
        names = sorted(releases, key=version)
        versions = [version(v) for v in names]
        self.bits = {aid: 1 << n for n, aid in enumerate(advisories)}
        self.weights = []
        toggles = [0] * (len(names) + 1)
        for aid, adv in advisories.items():
            bit = self.bits[aid]
            weight = impact(adv)
            for i in range(weight.bit_length()):
                if i == len(self.weights):
                    self.weights.append(0)
                if weight & (1 << i):
                    self.weights[i] |= bit
            spans = []
            for r in adv["ranges"]:
                lo, hi = r["introduced"], r["fixed"]
                spans.append((bisect_left(versions, version(lo)) if lo else 0,
                              bisect_left(versions, version(hi)) if hi else len(names)))
            # Toggle only the previously uncovered part of overlapping spans.
            end = 0
            for lo, hi in sorted(spans):
                start = max(lo, end)
                if start < hi:
                    toggles[start] ^= bit
                    toggles[hi] ^= bit
                    end = hi

        self.coverage = {}
        self.candidates = []
        active = 0
        for i, name in enumerate(names):
            if i == 0 or toggles[i]:
                active ^= toggles[i]
                # Only the first release of a run can be the earliest fix.
                self.candidates.append((self.risk(active), i, active, name))
            self.coverage[name] = (i, active)
        self.candidates.sort()

    def risk(self, mask):
        # Each plane holds the advisories with that bit set in their impact.
        return sum((mask & plane).bit_count() << i for i, plane in enumerate(self.weights))

    def best(self, current, late):
        position, exposed = self.coverage[current]
        best = None
        for base, i, target, name in self.candidates:
            if best is not None and base > best[0]:
                break
            if i <= position:
                continue
            closed = exposed & ~target
            if not closed:
                continue
            # Retained late exposures keep their 5x weight. New ones start at 1x.
            retained = late & target
            cost = base + (4 * self.risk(retained) if retained else 0)
            rank = cost, -closed.bit_count(), i, name
            if best is None or rank < best:
                best = rank
        if best is not None:
            cost, count, _, name = best
            return cost - self.risk(exposed) - 4 * self.risk(late), count, name


class Fleet:
    def __init__(self, initial=None):
        self.day = 0
        self.callers = {}
        self.tokens = {}
        self.retired = set()
        self.deployments = {}
        self.inventory = {}
        self.releases = defaultdict(set)
        self.advisories = {}
        self.by_package = defaultdict(dict)
        self.matches = defaultdict(dict)
        self.open = {}
        self.order = {}
        self.planned = set()
        self.rankings = {}
        self.summary = None
        self.names = []
        if initial is None:
            return
        for role in ("feed", "scanner", "ops"):
            self.tokens[role, None] = initial[role + "_token"]
        for team in initial["teams"]:
            self.tokens["team", team["team_id"]] = team["token"]
        self.callers = {val: caller for caller, val in self.tokens.items()}
        for dep in initial["deployments"]:
            name = dep["deployment_id"]
            self.deployments[name] = dict(dep, packages=[], last_scan_day=None)
            self.inventory[name] = {}
            self.open[name] = {}
        self.names = sorted(self.deployments)

    def check_path(self, action, name, team):
        if action in ("deployment", "scans", "changes"):
            dep = self.deployments.get(name)
            known(dep and (team is None or dep["team_id"] == team))
        elif action in ("advisory", "exploited"):
            known(name in self.advisories)

    def write(self, action, name, body):
        day = body["day"]
        conflict(day < self.day, "stale_time")
        # Each operation resolves possible state conflicts before modifying the projection.
        status, response = getattr(self, "do_" + action)(name, body, day)
        self.day = day
        self.summary = None
        if action not in ("plans", "tokens"):
            self.rankings.clear()
        return status, response

    def do_tokens(self, _, body, day):
        caller = (body.get("role", "team"), body.get("team_id"))
        known(caller in self.tokens)
        new = body["token"]
        conflict(new in self.callers or new in self.retired, "token_taken")
        old = self.tokens[caller]
        del self.callers[old]
        self.retired.add(old)
        self.tokens[caller] = new
        self.callers[new] = caller
        return 200, {"token": {k: v for k, v in body.items() if k != "token"}}

    def do_releases(self, _, body, day):
        released = self.releases[body["package"]]
        conflict(body["version"] in released, "already_released")
        released.add(body["version"])
        return 201, {"release": body}

    def covered(self, pkg, v):
        cache = self.matches[pkg]
        if v not in cache:
            cache[v] = {aid for aid, adv in self.by_package[pkg].items() if affected(adv, v)}
        return cache[v]

    def do_advisories(self, _, body, day):
        aid, pkg = body["advisory_id"], body["package"]
        conflict(aid in self.advisories, "already_exists")
        adv = body.copy()
        adv["published_day"] = adv.pop("day")
        adv["exploited_day"] = None
        self.advisories[aid] = self.by_package[pkg][aid] = adv
        for v, matches in self.matches[pkg].items():
            if affected(adv, v):
                matches.add(aid)
        dates = day, deadline(day, adv["severity"])
        for dep, installed in self.inventory.items():
            if pkg in installed and aid in self.matches[pkg][installed[pkg]]:
                self.open[dep][aid] = dates
                self.order.pop(dep, None)
        return 201, {"advisory": adv}

    def do_exploited(self, aid, body, day):
        adv = self.advisories[aid]
        conflict(adv["exploited_day"] is not None, "already_exploited")
        adv["exploited_day"] = day
        return 200, {"advisory": adv}

    def do_scans(self, dep, body, day):
        now = {p["package"]: p["version"] for p in body["packages"]}
        conflict(any(v not in self.releases.get(pkg, ()) for pkg, v in now.items()),
                 "unknown_release")
        previous = self.inventory[dep]
        for pkg in previous.keys() | now.keys():
            if previous.get(pkg) == now.get(pkg):
                continue
            before = self.covered(pkg, previous[pkg]) if pkg in previous else frozenset()
            after = self.covered(pkg, now[pkg]) if pkg in now else frozenset()
            if before != after:
                self.order.pop(dep, None)
                for aid in before - after:
                    del self.open[dep][aid]
                for aid in after - before:
                    self.open[dep][aid] = day, deadline(day, self.advisories[aid]["severity"])
        self.inventory[dep] = now
        record = self.deployments[dep]
        record.update(packages=sorted(body["packages"], key=lambda p: p["package"]),
                      last_scan_day=day)
        return 200, {"deployment": record}

    def do_changes(self, dep, body, day):
        record = self.deployments[dep]
        record.update({k: v for k, v in body.items() if k != "day"})
        return 200, {"deployment": record}

    def do_plans(self, _, body, day):
        conflict(day in self.planned, "already_planned")
        slots = body["slots"]
        weekday = day % 7
        if slots:
            # With unchanged inventory and advisories, weekday eligibility and
            # the first newly overdue exposure are the only time dependencies.
            cached = self.rankings.get(weekday)
            if cached is None or (cached[0] is not None and day > cached[0]):
                deadline_day = min((due for active in self.open.values()
                                    for _, due in active.values() if due >= day), default=None)
                self.rankings[weekday] = deadline_day, self.choose(day)
            upgrades = self.rankings[weekday][1][:slots]
        else:
            upgrades = []
        self.planned.add(day)
        return 201, {"plan": dict(body, upgrades=upgrades)}

    def choose(self, day):
        """Maximize immediate net risk removed for each pair, then across pairs."""
        targets = {}
        decisions = {}
        choices = []
        for dep in self.names:
            record = self.deployments[dep]
            if day % 7 not in record["windows"] or not self.open[dep]:
                continue
            for pkg, current in self.inventory[dep].items():
                exposed = self.covered(pkg, current)
                if not exposed:
                    continue
                if pkg not in targets:
                    targets[pkg] = Targets(self.releases[pkg], self.by_package[pkg])
                index = targets[pkg]
                # Criticality scales the entire score, so identical versions with
                # the same late advisories can share one target calculation.
                late = sum(index.bits[a] for a in exposed if day > self.open[dep][a][1])
                group = pkg, current, late
                if group not in decisions:
                    decisions[group] = index.best(current, late)
                if decisions[group] is None:
                    continue
                cost, count, v = decisions[group]
                choices.append((cost * record["criticality"], count, dep, pkg, v))
        return [{"deployment_id": dep, "package": pkg, "version": v}
                for _, _, dep, pkg, v in sorted(choices)[:1000]]

    def totals(self):
        if self.summary is None:
            count = overdue = exploited = risk = 0
            for dep, active in self.open.items():
                criticality = self.deployments[dep]["criticality"]
                count += len(active)
                for aid, (_, due) in active.items():
                    adv = self.advisories[aid]
                    late = self.day > due
                    overdue += late
                    exploited += adv["exploited_day"] is not None
                    risk += criticality * impact(adv) * (5 if late else 1)
            self.summary = dict(day=self.day, open_exposures=count, overdue=overdue,
                                exploited_open=exploited, risk=risk)
        return self.summary

    def exposures(self, team, query):
        require(all(len(values) == 1 for values in query.values()))
        selected = query.get("deployment_id", [None])[0]
        if selected is not None:
            self.check_path("deployment", selected, team)
        limit = query.get("limit", ["100"])[0]
        require(re.fullmatch(r"[0-9]+", limit) and len(limit.lstrip("0")) <= 3)
        limit = int(limit.lstrip("0") or "0")
        require(1 <= limit <= 500)
        start = cursor = ""
        if "after" in query:
            parts = query["after"][0].split("/")
            require(len(parts) == 2)
            start, cursor = parts
            identifier(start)
            identifier(cursor)
        rows = []
        for dep in ([selected] if selected is not None else self.names):
            if dep < start or (team and self.deployments[dep]["team_id"] != team):
                continue
            if dep not in self.order:
                self.order[dep] = sorted(self.open[dep])
            ids = self.order[dep]
            offset = bisect_right(ids, cursor) if dep == start else 0
            for aid in ids[offset:]:
                if len(rows) == limit:
                    return {"exposures": rows, "has_more": True}
                adv = self.advisories[aid]
                pkg = adv["package"]
                opened, due = self.open[dep][aid]
                rows.append(dict(deployment_id=dep, advisory_id=aid, package=pkg,
                                 version=self.inventory[dep][pkg], opened_day=opened,
                                 fix_by=due, exploited=adv["exploited_day"] is not None,
                                 overdue=self.day > due))
        return {"exposures": rows, "has_more": False}
