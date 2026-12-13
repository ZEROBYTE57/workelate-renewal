"""Replay the boarding story.  python demo.py [data/10000/shuttle] [--login EMAIL]

Shows one rider at every minute they asked, compares another rider, then
replays a duplicate event and applies a live change. Nothing is sent.
"""
import argparse
import sys
from pathlib import Path

from solve import load, moment, read


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("folder", type=Path, nargs="?", default=Path(__file__).parent / "data/10000/shuttle")
    cli.add_argument("--login", default="mira.sen@tamarind.example")
    args = cli.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    shuttle, questions = load(args.folder), list(read(args.folder, "questions"))
    mine = sorted((q for q in questions if q["login"].lower() == args.login.lower()), key=lambda q: moment(q["at"]))
    if not mine:
        sys.exit("No questions from " + args.login)
    for q in mine:
        print(shuttle.explain(q) + "\n")

    nine = next((q for q in mine if moment(q["at"]) == moment("2026-12-14T09:00+05:30")), mine[-1])
    here = shuttle.answer(nine)
    for q in questions:  # somebody at the same gate whose bus did not move
        other = shuttle.answer(q)["decision"]
        if (q["at"] == nine["at"] and q["text"] == nine["text"] and other and here["decision"]
                and other["route"] != here["decision"]["route"] and other["gate"]):
            print("Another rider, same question, same minute:\n" + shuttle.explain(q) + "\n")
            break

    print("Tempting records for the %s answer:" % nine["at"][11:16])
    print("\n".join("  " + t for t in shuttle.tempting(nine, here, args.folder)) + "\n")

    if here["passage"] and here["passage"]["trip"] and here["decision"]["gate"]:
        print("Live change: the marshal confirms a different gate at %s. The sheet has not caught up." % nine["at"][11:16])
        event = {"id": "demo-marshal", "org": nine["org"], "trip": here["passage"]["trip"],
                 "route": here["decision"]["route"], "day": nine["at"][:10], "at": nine["at"], "revision": 10**6,
                 "kind": "marshal", "status": "confirmed", "gate": here["decision"]["gate"] + 1,
                 "access_ends": None, "departure": "09:10"}
        for turn in ("first copy ", "second copy"):
            print("  %s stored: %s" % (turn, shuttle.apply("dispatch", event)))
        print(shuttle.explain(nine))


if __name__ == "__main__":
    main()
