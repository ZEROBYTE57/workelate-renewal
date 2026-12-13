"""Write ../docs/mira.html, a click-through of Mira's morning.  python build_demo.py

Every fact on the page comes from solve.py run on the 10,000-person data.
"""
import json
from pathlib import Path

from solve import clock, load, moment, read

HERE = Path(__file__).parent
FOLDER = HERE / "data/10000/shuttle"
LOGIN = "mira.sen@tamarind.example"


def rider(shuttle, q):
    """One rider's answer, worded by solve.py."""
    a, lines = shuttle.answer(q), shuttle.explain(q).split("\n")
    d, org, day = a["decision"], q["org"], q["at"][:10]
    route, words = lines[1].strip().split(": ", 1)
    verdict, _, leaves = words.partition(" Your bus leaves")

    def gate(kind):
        rows = shuttle.board.get((org, a["passage"]["trip"], day, kind))
        return next(("Gate %d" % r[3] for r in rows if r[0] == d[kind]), "Nothing valid yet")

    return {
        "verdict": verdict.split(". ")[0].rstrip(".") + ".",
        "detail": (verdict.split(". ", 1)[1] + " " if ". " in verdict else "") + "Your bus leaves" + leaves,
        "gate": d["gate"],
        "facts": {"Route": route, "Approved sheet": gate("sheet"), "Boarding staff": gate("marshal"),
                  "Personal note": a["note"]["text"] if a["note"] else "Nothing to show"},
        "evidence": {"Route": a["passage"]["mail"], "Approved sheet": d["sheet"], "Boarding staff": d["marshal"],
                     "Personal note": a["note"] and a["note"]["source"]},
    }


def main():
    shuttle, questions = load(FOLDER), list(read(FOLDER, "questions"))
    mine = sorted((q for q in questions if q["login"].lower() == LOGIN), key=lambda q: moment(q["at"]))
    stops = []
    for q in mine:
        answer = shuttle.answer(q)
        stops.append(dict(rider(shuttle, q), time=clock(moment(q["at"])), question=q["text"],
                          tempting=list(shuttle.tempting(q, answer, FOLDER))))
        robin = next((r for r in questions if r["at"] == q["at"] and r["login"].startswith("robin.kaur.")
                      and r["text"] == q["text"]), None)
        if robin:
            stops[-1]["other"] = dict(rider(shuttle, robin), name="Robin Kaur")
    data = json.dumps(stops, ensure_ascii=False).replace("<", "\\u003c")
    page = (HERE / "demo_template.html").read_text(encoding="utf-8").replace("/*DATA*/[]", data)
    (HERE.parent / "docs/mira.html").write_text(page, encoding="utf-8", newline="\n")
    print("docs/mira.html: %d stops" % len(stops))


if __name__ == "__main__":
    main()
