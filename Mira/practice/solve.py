"""Solve the four shuttle exercises. Python 3.9+, standard library only.

    python solve.py people  data/1000  --out output/people-1000.jsonl
    python solve.py memory  data/1000  --out output/memory-1000.jsonl
    python solve.py context data/1000  --out output/context-1000.jsonl
    python solve.py rush    data/10000 --out output/rush-10000.jsonl [--workers 20]

Add --baseline for the simple version of the same track, --stats for timings.
Nothing is sent, printed or booked. Every action is a proposal.
"""
import argparse
import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))
from measure import peak_mib


def read(folder, name):
    path = Path(folder) / (name + ".jsonl")
    with path.open(encoding="utf-8-sig") as lines:
        for number, line in enumerate(lines, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except ValueError:
                    sys.exit("%s: line %d is not valid JSON." % (path, number))


class Index:
    """Rows grouped by a key function, unique by id. Counts the rows it hands out."""

    def __init__(self, key, rows=(), scan=False, unique=lambda r: r["id"]):
        self.key, self.scan, self.unique = key, scan, unique
        self.groups, self.rows = defaultdict(dict), {}
        self.lookups = self.inspected = 0
        for row in rows:
            self.put(row)

    def put(self, row):
        """Returns False for an exact replay. A changed row replaces the old one."""
        id = self.unique(row)
        old = self.rows.get(id)
        if old == row:
            return False
        if old:
            del self.groups[self.key(old)][id]
        self.rows[id] = row
        self.groups[self.key(row)][id] = row
        return True

    def get(self, key):
        if self.scan:  # baseline: look at every row
            self.inspected += len(self.rows)
            rows = [r for r in self.rows.values() if self.key(r) == key]
        else:
            rows = list(self.groups[key].values()) if key in self.groups else []
            self.inspected += len(rows)
        self.lookups += 1
        return rows


# 01 people: exactly one eligible person, or ask
class People:
    queries = "people_queries"

    def __init__(self, folder, scan=False):
        # Two operators may use the same user ID, so a person is the pair of both.
        self.directory = Index(lambda r: (r["org"], r["route"]), read(folder, "directory"), scan,
                               unique=lambda r: (r["org"], r["id"]))

    @staticmethod
    def tidy(name):
        return (name or "").strip().casefold()

    def candidates(self, q):
        wanted = self.tidy(q["name"])
        return [r for r in self.directory.get((q["org"], q["route"]))
                if r["state"] == "member" and r["active"]
                and q["role"] in (None, r["role"])
                and (r["id"] == q["caller"] if wanted == "me" else self.tidy(r["name"]) == wanted)]

    def answer(self, q):
        found = self.candidates(q)
        action = "match" if len(found) == 1 else "ask" if found else "none"
        return {"q": q["q"], "action": action, "user": found[0]["id"] if action == "match" else None}

    def say(self, q):
        found = self.candidates(q)
        if not found:
            return "No active %s on %s is called \"%s\". Check the spelling or the route." % (
                q["role"] or "member", q["route"], q["name"])
        if len(found) == 1:
            return "Preview: hand off to %s, %s on %s (%s). Nothing has been sent." % (
                found[0]["name"], found[0]["role"], q["route"], found[0]["id"])
        roles = sorted(r["role"] for r in found)
        if len(set(roles)) == len(roles):
            return "Which %s do you mean: the %s?" % (found[0]["name"], " or the ".join(roles))
        return "%d people on %s match %s. Which one do you mean: %s?" % (
            len(found), q["route"], found[0]["name"], " or ".join(sorted(r["id"] for r in found)))

    def counts(self, org="TW"):
        rows = [r for r in self.directory.rows.values() if r["org"] == org]
        members = [r for r in rows if r["state"] == "member"]
        active = sum(r["active"] for r in members)
        return {"members": len(members), "active": active, "deactivated": len(members) - active,
                "invites": sum(r["state"] == "invite" for r in rows),
                "orphans": sum(r["state"] == "orphan" for r in rows)}


# 02 memory: what the plan said then, minus what must not be shown now
class Memory:
    queries = "memory_queries"

    def __init__(self, folder, scan=False):
        self.facts = Index(lambda r: (r["org"], r["route"], r["owner"]), read(folder, "facts"), scan)
        self.plans = None if scan else {}  # (org, route, viewer, plan time) -> fact ids only
        self.hits = 0

    def put(self, fact):
        changed = self.facts.put(fact)
        if changed and self.plans is not None:
            self.plans.clear()
        return changed

    def plan(self, org, route, viewer, when):
        """Facts in force at plan time. The cache holds ids, never text, and no permission."""
        key = (org, route, viewer, when)
        if self.plans is not None and key in self.plans:
            self.hits += 1
            return self.plans[key]
        ids = [f["id"] for owner in (None, viewer) for f in self.facts.get((org, route, owner))
               if f["start"] <= when and (f["end"] is None or when < f["end"])]
        if self.plans is not None:
            self.plans[key] = ids
        return ids

    def answer(self, q):
        out = {"q": q["q"], "gate": None, "note": None, "sources": []}
        for id in self.plan(q["org"], q["route"], q["viewer"], q["as_of"] or q["at"]):
            f = self.facts.rows[id]
            # Checked at request time on every answer, including cache hits.
            if any(f[k] is not None and f[k] <= q["at"] for k in ("forgot_at", "revoked_at")):
                continue
            out[f["field"]] = f["value"]
            out["sources"].append(id)
        out["sources"].sort()
        return out

    def say(self, q):
        a = self.answer(q)
        gate = "Gate %s" % a["gate"] if a["gate"] is not None else "no gate"
        return "At %s the plan for %s said %s.%s" % (
            q["as_of"] or q["at"], q["route"], gate, " Your note: %s." % a["note"] if a["note"] else "")


# 03 context: print only when the sheet and the marshal agree
class Context:
    queries = "context_queries"
    proof = (("docs", "approved"), ("board", "confirmed"))

    def __init__(self, folder, scan=False):
        self.blocks = Index(lambda r: (r["org"], r["route"], r["day"]), read(folder, "blocks"), scan)

    def answer(self, q):
        blocks = [b for b in self.blocks.get((q["org"], q["route"], q["day"])) if b["readable"]]
        cited = []
        for kind, state in self.proof:
            valid = [b for b in blocks if b["kind"] == kind and b["state"] == state]
            if valid:
                cited.append(max(valid, key=lambda b: b["rev"]))
        left = q["budget"] - sum(b["cost"] for b in cited)
        if left < 0:
            raise ValueError("%s: the two proof records do not fit the budget" % q["q"])
        prints = len(cited) == 2 and cited[0]["gate"] == cited[1]["gate"]
        gate = cited[0]["gate"] if prints else None
        packed = list(cited)
        if prints:
            # Cheapest guide for each topic, cheapest topics first: no other choice fits more topics.
            cheapest = {}
            for b in blocks:
                if b["kind"] == "guide" and b["state"] == "approved" and b["gate"] == gate:
                    old = cheapest.get(b["topic"])
                    if old is None or (b["cost"], b["id"]) < (old["cost"], old["id"]):
                        cheapest[b["topic"]] = b
            for b in sorted(cheapest.values(), key=lambda b: (b["cost"], b["id"])):
                if b["cost"] <= left:
                    packed.append(b)
                    left -= b["cost"]
        return {"q": q["q"], "action": "print" if prints else "hold", "gate": gate,
                "citations": [b["id"] for b in cited], "packed": [b["id"] for b in packed]}

    def say(self, q):
        a = self.answer(q)
        cited = [self.blocks.rows[i] for i in a["citations"]]
        if a["action"] == "print":
            extra = [self.blocks.rows[i]["topic"] for i in a["packed"] if i not in a["citations"]]
            used = sum(self.blocks.rows[i]["cost"] for i in a["packed"])
            return "Print the sign for %s: Gate %s. Sheet %s and marshal check %s agree. Also packed: %s (%d of %d units)." % (
                q["route"], a["gate"], *a["citations"], ", ".join(extra) or "nothing", used, q["budget"])
        if len(cited) == 2:
            return "Wait before printing %s. Sheet %s says Gate %s and marshal check %s says Gate %s." % (
                q["route"], cited[0]["id"], cited[0]["gate"], cited[1]["id"], cited[1]["gate"])
        have = {b["kind"] for b in cited}
        missing = [n for k, n in (("docs", "an approved sheet"), ("board", "a marshal confirmation")) if k not in have]
        return "Wait before printing %s. We don't have %s you can see." % (q["route"], " or ".join(missing))


# 04 rush: as many full updates as the clock allows
FULL, BASIC, FAIL, BACKOFF = 1200, 250, 400, 2000
OPEN_BY, ALL_BY = 120_000, 300_000


def shape(workers, full, basic, fails):
    """Split attempts into workers so nobody runs past ALL_BY. None if this split can't.

    250b + 400c is a multiple of 1200 when b = 8c (mod 24). Such a worker can be
    filled to the last millisecond, which leaves all the slack to the final worker.
    """
    share = lambda n, w: n // workers + (w < n % workers)
    even = [(share(full, w), share(basic, w), share(fails, w)) for w in range(workers)]
    if all(a * FULL + b * BASIC + c * FAIL <= ALL_BY for a, b, c in even):
        return even
    plan = []
    for w in range(workers):
        left = workers - w
        c = fails // left + (fails % left > 0)
        if left == 1:
            a, b = full, basic
        else:
            def waste(b):
                return (ALL_BY - c * FAIL - b * BASIC) % FULL
            near = round(basic / left)
            options = [b for b in range(max(0, near - 24), min(basic, near + 24) + 1)
                       if c * FAIL + b * BASIC <= ALL_BY]
            if not options:
                return None
            b = min(options, key=lambda b: (waste(b), abs(b - near)))
            a = min(full, (ALL_BY - c * FAIL - b * BASIC) // FULL)
        if a * FULL + b * BASIC + c * FAIL > ALL_BY:
            return None
        plan.append((a, b, c))
        full, basic, fails = full - a, basic - b, fails - c
    return plan


def place(plan, jobs, opens, chosen):
    """Order on each worker: failed attempts of people who opened the page, their full
    briefs, everyone else's failed attempts, quick briefs, then the remaining full briefs."""
    workers = range(len(plan))
    rows, ready, tails = [], {}, [0] * len(plan)

    def spread(count, room):
        """Give each item to the least busy worker that still has room."""
        given, load = [0] * len(plan), list(tails)
        for _ in range(count):
            free = [w for w in workers if given[w] < room[w][0]]
            if not free:
                return None
            w = min(free, key=lambda w: (load[w], w))
            given[w] += 1
            load[w] += room[w][1]
        return given

    def fail(users, counts):
        users = iter(users)
        for turn in range(max(counts, default=0)):
            for w in workers:
                if turn < counts[w]:
                    user = next(users)
                    rows.append((user, w, tails[w], "full" if user in chosen else "basic", None))
                    tails[w] += FAIL
                    ready[user] = tails[w] + BACKOFF

    def deliver(users, counts, mode, length):
        """Retries go last in their stage, so their wait is spent on other people."""
        users = iter(sorted(users, key=lambda u: (ready.get(u, 0), u)))
        for turn in range(max(counts, default=0)):
            for w in sorted(workers, key=lambda w: (tails[w], w)):
                if turn < counts[w]:
                    user = next(users)
                    start = max(tails[w], ready.get(user, 0))
                    tails[w] = start + length
                    if tails[w] > (OPEN_BY if user in opens else ALL_BY):
                        return False
                    rows.append((user, w, start, mode, jobs[user]["gate"]))
        return True

    failing = sorted(u for u, j in jobs.items() if j["fail_first"])
    urgent = [u for u in failing if u in opens]
    early = spread(len(urgent), [(c, FAIL) for _, _, c in plan])
    fail(urgent, early)
    quota = spread(len(opens), [(a, FULL) for a, _, _ in plan])
    if quota is None or not deliver(opens, quota, "full", FULL):
        return None
    fail([u for u in failing if u not in opens], [c - e for (_, _, c), e in zip(plan, early)])
    if (deliver(set(jobs) - chosen, [b for _, b, _ in plan], "basic", BASIC)
            and deliver(chosen - opens, [a - o for (a, _, _), o in zip(plan, quota)], "full", FULL)):
        return rows
    return None


def rush(folder, workers=24, baseline=False):
    jobs = {j["user"]: j for j in read(folder, "jobs")}
    opens = {e["user"] for e in read(folder, "events") if e["trigger"] == "open"} & set(jobs)
    fails = sum(j["fail_first"] for j in jobs.values())
    # Full briefs go to people who opened the page, then to people on hold: they need the reason most.
    queue = sorted(jobs, key=lambda u: (u not in opens, jobs[u]["gate"] is not None, u))
    spare = workers * ALL_BY - fails * FAIL - len(jobs) * BASIC
    ceiling = min(len(jobs), spare // (FULL - BASIC))
    urgent = sum(jobs[u]["fail_first"] for u in opens)
    if ceiling < len(opens) or len(opens) * FULL + urgent * FAIL > workers * OPEN_BY:
        raise ValueError("%d workers cannot give every opened page a full brief in time" % workers)
    for full in [len(opens)] if baseline else range(ceiling, len(opens) - 1, -1):
        plan = shape(workers, full, len(jobs) - full, fails)
        rows = plan and place(plan, jobs, opens, set(queue[:full]))
        if rows:
            return [dict(zip(("user", "worker", "start_ms", "mode", "gate"), r)) for r in rows], ceiling
    raise ValueError("No schedule found that meets both deadlines")


def rush_report(rows):
    ends = sorted(r["start_ms"] + (FULL if r["mode"] == "full" else BASIC) for r in final_attempts(rows))
    full = sum(r["mode"] == "full" for r in final_attempts(rows))
    return {"delivered": len(ends), "full": full, "p95_ms": ends[math.ceil(.95 * len(ends)) - 1], "last_ms": ends[-1]}


def final_attempts(rows):
    last = {}
    for r in rows:
        if r["user"] not in last or r["start_ms"] > last[r["user"]]["start_ms"]:
            last[r["user"]] = r
    return list(last.values())


TRACKS = {"people": People, "memory": Memory, "context": Context}


def main():
    began = time.perf_counter()
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("track", choices=[*TRACKS, "rush"])
    cli.add_argument("folder", type=Path, help="directory containing the input files")
    cli.add_argument("--out", type=Path, help="output file (default: standard output)")
    cli.add_argument("--workers", type=int, default=24, help="rush only")
    cli.add_argument("--baseline", action="store_true")
    cli.add_argument("--stats", action="store_true", help="print timings to standard error")
    args = cli.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    stats = {}
    if args.track == "rush":
        try:
            answers, ceiling = rush(args.folder, args.workers, args.baseline)
        except ValueError as problem:
            sys.exit(str(problem))
        stats = dict(rush_report(answers), full_ceiling=ceiling)
    else:
        solver = TRACKS[args.track](args.folder, scan=args.baseline)
        stats["load_s"] = round(time.perf_counter() - began, 4)
        queries = list(read(args.folder, solver.queries))
        try:
            answers = [solver.answer(q) for q in queries]
        except ValueError as problem:
            sys.exit(str(problem))
    out = args.out.open("w", encoding="utf-8", newline="\n") if args.out else sys.stdout
    for a in answers:
        out.write(json.dumps(a, ensure_ascii=False) + "\n")
    if args.out:
        out.close()
    if args.stats:
        stats["total_s"] = round(time.perf_counter() - began, 4)
        if args.track != "rush":
            times = []
            for _ in range(5):
                for q in queries:
                    t = time.perf_counter()
                    solver.answer(q)
                    times.append(time.perf_counter() - t)
            times.sort()
            index = next(v for v in vars(solver).values() if isinstance(v, Index))
            stats["rows_per_lookup"] = round(index.inspected / index.lookups, 1)
            stats["warm_p95_us"] = round(times[math.ceil(.95 * len(times)) - 1] * 1e6, 1)
        stats["peak_mib"] = round(peak_mib(), 1)
        print(json.dumps(stats), file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as missing:
        sys.exit("File not found: %s" % missing.filename)
