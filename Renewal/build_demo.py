"""Write ../docs/index.html, a click-through of the Pune afternoon.  python build_demo.py

Every fact on the page comes from solve.py run on the 1,000-person data.
"""
import json
from collections import Counter
from pathlib import Path

from solve import Case, clock, load, moment, read, rupees, stamp

HERE = Path(__file__).parent


def stop(store, q):
    case = Case(store, q)
    a, lines = case.answer(), case.explain().split("\n")
    price, approval, follow = a["price"], a["approval"], a["followup"]
    votes = {s["id"]: s["decision"] for s in case.rows("signoffs", price["quote"])}
    receipt = follow["receipt"]
    sent = next((m for m in case.mail if m["id"] == receipt), None)
    step = next(l for l in lines if l.startswith("  Next: "))[8:].replace(" below.", ".")
    until = "%s on %s" % (clock(case.terms["until"]), stamp(case.terms["until"])[:10])
    return {
        "time": clock(case.at),
        "question": q["text"],
        "held": bool(receipt),
        "buses": case.terms["buses"],
        "detail": ("The booking desk received the request at %s. The buses are held until %s."
                   % (clock(moment(sent["at"])), until) if sent else
                   "A valid request must reach %s before %s." % (a["agreement"]["desk"], clock(case.terms["cutoff"]))),
        "facts": {
            "Responsible now": case.name(follow["owner"]),
            "Promise": "Due %s, %s" % (clock(moment(follow["due"])), follow["state"]),
            "Latest valid offer": "%s a year, up %d.%02d%%" % ((rupees(price["annual"]),) + divmod(price["bps"], 100)),
            "Finance": votes.get(approval["finance"], "no decision on this offer"),
            "VP": votes.get(approval["vp"], "no decision on this offer"),
            "Price": "approved for review" if approval["cleared"] else "not approved",
            "Reminder": a["next"]["reminder"],
        },
        "evidence": {
            "Responsible now": follow["handoff"] or case.task["id"],
            "Promise": receipt or case.task["id"],
            "Latest valid offer": price["quote"],
            "Finance": approval["finance"],
            "VP": approval["vp"],
            "Price": approval["policy"],
            "Reminder": a["next"]["ledger"],
        },
        "costs": [["Originally signed", rupees(a["agreement"]["original"])],
                  ["Paid today", rupees(a["agreement"]["current"])],
                  ["Latest valid offer", rupees(price["annual"])],
                  ["Year one, with mobilisation", rupees(price["year_one"])]],
        "next": step[0].upper() + step[1:],
        "draft": case.supplier_draft() if a["next"]["action"] == "request_hold" else None,
        "holds": list(case.false_holds(receipt)),
        "offers": list(case.false_offers()),
    }


def main():
    folder = HERE / "data/1000/renewal"
    store, questions = load(folder), list(read(folder, "questions"))
    task = Counter(q["task"] for q in questions).most_common(1)[0][0]
    stops = sorted((q for q in questions if q["task"] == task), key=lambda q: moment(q["at"]))
    stops = [stop(store, q) for q in stops if Case(store, q).answer()["agreement"]]
    data = json.dumps(stops, ensure_ascii=False).replace("<", "\\u003c")
    page = (HERE / "demo_template.html").read_text(encoding="utf-8").replace("/*DATA*/[]", data)
    (HERE.parent / "docs/index.html").write_text(page, encoding="utf-8", newline="\n")
    print("docs/index.html: %d stops" % len(stops))


if __name__ == "__main__":
    main()
