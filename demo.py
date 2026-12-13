"""Replay one renewal through the afternoon.  python demo.py [data/1000/renewal] [--task ID]

Shows what changed at each stop, keeps one simulated reminder, then replays a
duplicate event and applies a live change. Nothing is sent.
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

from solve import Case, ReminderBoard, load, moment, read


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("folder", type=Path, nargs="?", default=Path(__file__).parent / "data/1000/renewal")
    cli.add_argument("--task", help="default: the task with the most questions")
    args = cli.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    store, questions = load(args.folder), list(read(args.folder, "questions"))
    task = args.task or Counter(q["task"] for q in questions).most_common(1)[0][0]
    stops = sorted((q for q in questions if q["task"] == task), key=lambda q: moment(q["at"]))
    stops = [q for q in stops if Case(store, q).answer()["agreement"]]
    if not stops:
        sys.exit("Nobody who asked about %s may see it." % task)

    board, before = ReminderBoard(), set()
    for q in stops:
        lines = Case(store, q).explain().split("\n")
        print(lines[0] if not before else lines[0][:5] + "  changed since the last stop:")
        new = [l for l in lines[1:] if l not in before]
        print("\n".join(new) if new else "  nothing")
        before = set(lines)
        answer = Case(store, q).answer()
        first, second = board.show(q, answer), board.show(q, answer)
        print("  [reminder board: %s, same request replayed: %s, visible now: %d]\n" % (
            "updated" if first else "unchanged", "updated" if second else "unchanged", len(board.visible)))

    # A live change at the first stop: the responsible person gets a valid request delivered.
    q = stops[0]
    case = Case(store, q)
    answer = case.answer()
    if answer["followup"]["receipt"] or answer["followup"]["state"] == "expired":
        return
    event = {"id": "demo-receipt", "org": q["org"], "room": case.room, "at": q["at"], "thread": "demo",
             "sender": case.email(answer["followup"]["owner"]), "to": case.terms["desk"], "subject": "Request",
             "body": "HOLD %s / capacity request" % case.terms["lot"], "delivery": "delivered", "files": []}
    print("Live change at the first stop: a valid request is delivered.")
    for turn in ("first copy ", "second copy"):
        stored = store.put("mail", event)
        step = Case(store, q).answer()
        print("  %s stored: %-5s  state: %s, action: %s, reminder: %s" % (
            turn, stored, step["followup"]["state"], step["next"]["action"], step["next"]["reminder"]))


if __name__ == "__main__":
    main()
