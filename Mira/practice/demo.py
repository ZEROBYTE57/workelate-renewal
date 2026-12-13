"""Show all four exercises on route R017.  python demo.py [data/1000]

Everything is a preview. Nothing is sent or printed on paper.
"""
import sys
from collections import Counter
from pathlib import Path

from solve import ALL_BY, Context, Memory, People, read, rush, rush_report


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "data/1000"

    print("01 WHO SHOULD DEV CONTACT?")
    people = People(folder)
    queries = [q for q in read(folder, "people_queries")]
    print("  Company: " + ", ".join("%d %s" % (n, k) for k, n in people.counts().items()))
    route = next((q["route"] for q in queries if q["route"] == "R017"), queries[0]["route"])
    matched = None
    for q in queries:
        if q["route"] == route:
            print("  \"%s\"%s -> %s" % (q["name"], ", " + q["role"] if q["role"] else "", people.say(q)))
            if q["role"] and people.answer(q)["action"] == "match":
                matched = matched or q
    if matched:
        person = people.directory.rows[matched["org"], people.answer(matched)["user"]]
        people.directory.put(dict(person, active=False))
        print("  That account is deactivated after the preview -> " + people.say(matched))
    print("  Rows read per lookup: %.0f of %d\n" % (
        people.directory.inspected / people.directory.lookups, len(people.directory.rows)))

    print("02 WHAT SHOULD CHIEF REMEMBER?")
    memory = Memory(folder)
    queries = list(read(folder, "memory_queries"))
    asked = Counter(q["viewer"] for q in queries if q["route"] == route)
    viewer = max(asked, key=lambda v: (asked[v], any(memory.answer(q)["note"] for q in queries if q["viewer"] == v)))
    for q in queries:
        if q["viewer"] == viewer:
            print("  asked %s -> %s Sources: %s" % (q["at"], memory.say(q), ", ".join(memory.answer(q)["sources"])))
    print("  The cache keeps fact ids only. Every hit is checked again for deletions (%d hits).\n" % memory.hits)

    print("03 CAN DEV PRINT THE NEW SIGN?")
    context = Context(folder)
    queries = sorted(read(folder, "context_queries"), key=lambda q: q["route"] != route)
    shown = set()
    for q in queries:
        a = context.answer(q)
        kind = (a["action"], len(a["citations"]))
        if kind not in shown:
            shown.add(kind)
            print("  " + context.say(q))
    print()

    print("04 CAN EVERYONE GET THE UPDATE IN TIME?")
    jobs = {j["user"]: j for j in read(folder, "jobs")}
    events = list(read(folder, "events"))
    print("  %d triggers for %d people. Repeats are grouped, so nobody gets two messages." % (len(events), len(jobs)))
    for workers in (24, 20):
        rows, ceiling = rush(folder, workers)
        r = rush_report(rows)
        print("  %d workers: %d of %d full (the most that fit is %d), last at %.1fs of %ds" % (
            workers, r["full"], r["delivered"], ceiling, r["last_ms"] / 1000, ALL_BY // 1000))
    rows, _ = rush(folder)
    user = next(u for u, j in sorted(jobs.items()) if j["fail_first"] and j["gate"] is None)
    print("  One person whose first attempt failed:")
    for r in sorted((r for r in rows if r["user"] == user), key=lambda r: r["start_ms"]):
        print("    %6d ms  worker %d  %s" % (r["start_ms"], r["worker"], r["mode"]))
    print("    Brief: %s, gate not confirmed yet because dispatch has not cleared this route. "
          "Please ask the transport desk." % jobs[user]["route"])


if __name__ == "__main__":
    main()
