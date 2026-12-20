"""Strict wire schemas. State-dependent checks run only after key lookup and time checks."""
import json
import re
from functools import lru_cache


class Problem(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code

    def response(self):
        return self.status, {"error": {"code": self.code, "message": self.code.replace("_", " ")}}


def require(ok):
    if not ok:
        raise Problem(422, "validation_failed")


def known(ok):
    if not ok:
        raise Problem(404, "not_found")


def conflict(bad, code):
    if bad:
        raise Problem(409, code)


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def decode(raw):
    try:
        return json.loads(raw.decode("utf8"), object_pairs_hook=unique_object,
                          parse_constant=lambda _: require(False))
    except (ValueError, RecursionError):
        raise Problem(422, "validation_failed") from None


def fields(obj, required, optional=""):
    must = set(required.split())
    require(type(obj) is dict and must <= obj.keys() <= must.union(optional.split()))


def array(value):
    require(type(value) is list)
    return value


def number(value, low=0, high=None):
    require(type(value) is int and low <= value and (high is None or value <= high))


def token(value):
    require(type(value) is str and value)


def identifier(value):
    require(type(value) is str and re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", value))


def package(value):
    require(type(value) is str and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", value))


@lru_cache(maxsize=8192)
def version(value):
    require(re.fullmatch(r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}", value))
    return tuple(map(int, value.split(".")))


def release(item):
    package(item["package"])
    require(type(item["version"]) is str)
    version(item["version"])


def settings(obj):
    if "criticality" in obj:
        number(obj["criticality"], 1, 5)
    if "windows" in obj:
        days = array(obj["windows"])
        for day in days:
            number(day, 0, 6)
        require(days and len(days) == len(set(days)))


def reset(body):
    fields(body, "teams deployments feed_token scanner_token ops_token")
    tokens = [body[k] for k in ("feed_token", "scanner_token", "ops_token")]
    teams = set()
    for team in array(body["teams"]):
        fields(team, "team_id token")
        name = team["team_id"]
        identifier(name)
        require(name not in teams)
        teams.add(name)
        tokens.append(team["token"])
    for value in tokens:
        token(value)
    require(len(tokens) == len(set(tokens)))
    deployments = set()
    for dep in array(body["deployments"]):
        fields(dep, "deployment_id team_id criticality windows")
        name = dep["deployment_id"]
        identifier(name)
        identifier(dep["team_id"])
        require(name not in deployments and dep["team_id"] in teams)
        deployments.add(name)
        settings(dep)


def mutation(action, body):
    require(type(body) is dict and "day" in body)
    number(body["day"])
    if action == "tokens":
        fields(body, "day token", "role team_id")
        require(len(body) == 3)
        token(body["token"])
        if "role" in body:
            require(body["role"] in ("feed", "scanner"))
        else:
            identifier(body["team_id"])
    elif action == "releases":
        fields(body, "day package version")
        release(body)
    elif action == "advisories":
        fields(body, "day advisory_id package ranges severity likelihood")
        identifier(body["advisory_id"])
        package(body["package"])
        number(body["severity"], 0, 100)
        number(body["likelihood"], 0, 1000)
        require(1 <= len(array(body["ranges"])) <= 10)
        for span in body["ranges"]:
            fields(span, "introduced fixed")
            lo, hi = span["introduced"], span["fixed"]
            for v in (lo, hi):
                if v is not None:
                    require(type(v) is str)
                    version(v)
            require(lo is None or hi is None or version(lo) < version(hi))
    elif action == "exploited":
        fields(body, "day")
    elif action == "scans":
        fields(body, "day packages")
        seen = set()
        for item in array(body["packages"]):
            fields(item, "package version")
            release(item)
            require(item["package"] not in seen)
            seen.add(item["package"])
    elif action == "changes":
        fields(body, "day", "windows criticality")
        require(len(body) >= 2)
        settings(body)
    elif action == "plans":
        fields(body, "day slots")
        number(body["slots"], 0, 1000)
    else:
        require(False)
