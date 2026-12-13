"""Answer every renewal question in a data folder. Python 3.9+, standard library only.

    python solve.py data/1000/renewal --out pilot.jsonl
    python solve.py data/1000/renewal --explain QUESTION_ID
    python solve.py data/1000/renewal --updates changes.jsonl --out changed.jsonl

An updates file holds one {"table": "mail", "row": {...}} object per line.
Replaying a row that is already stored changes nothing. The same id with new
content replaces the old row. Nothing is ever sent, signed or booked.
"""
import argparse
import gc
import json
import re
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from itertools import islice
from pathlib import Path

from measure import peak_mib

IST = timezone(timedelta(hours=5, minutes=30))
# How each table is grouped. Every key starts with the organisation.
KEYS = {
    "staff": lambda r: (r["org"], r["id"]),
    "tasks": lambda r: (r["org"], r["id"]),
    "access": lambda r: (r["org"], r["room"], r["viewer"]),
    "documents": lambda r: (r["org"], r["room"]),
    "mail": lambda r: (r["org"], r["room"]),
    "policy": lambda r: (r["org"], r["room"]),
    "chat": lambda r: (r["org"], r["room"], r["link"]),
    "signoffs": lambda r: (r["org"], r["room"], r["quote"]),
    "handoffs": lambda r: (r["org"], r["room"], r["task"]),
    "reminders": lambda r: (r["org"], r["room"], r["task"]),
}
GROUPS = ("agreement", "price", "approval", "followup", "next")
MONEY_LINE = re.compile(r"(.+?) *\| *INR *(-?\d[\d,]*) *\| *(month|year|once)")
PER_YEAR = {"month": 12, "year": 1, "once": 1}
SCHEDULE = re.compile(r"^Schedule (\S+)\. ", re.M)
SUPPLIER = re.compile(r"^Only offers from (\S+) count\.", re.M)
BOOKING = re.compile(r"^Write to (\S+) before (\S+) to keep (\d+) buses available until (\S+)\. ", re.M)
PAUSE = "Pause supplier contact"


@lru_cache(maxsize=None)
def moment(text):
    """ISO timestamp with any offset -> comparable epoch seconds. None stays None."""
    if text is None:
        return None
    return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp())


def stamp(seconds):
    return datetime.fromtimestamp(seconds, IST).isoformat(timespec="minutes")


def clock(seconds):
    return stamp(seconds)[11:16]


def same_address(a, b):
    return a.strip().lower() == b.strip().lower()


def latest(rows):
    return max(rows, key=lambda r: (moment(r["at"]), r["id"]), default=None)


@lru_cache(maxsize=None)
def charges(text):
    """{'fleet': yearly or one-time INR} from the printed lines.

    None if any price line can't be read. Skipping it would understate the price.
    """
    found = {}
    for line in text.splitlines():
        if "INR" in line or "|" in line:
            parts = MONEY_LINE.fullmatch(line.strip())
            label = parts and parts.group(1).lower()
            if not parts or label in found:
                return None
            found[label] = int(parts.group(2).replace(",", "")) * PER_YEAR[parts.group(3)]
    return found


def charge(text, label):
    return (charges(text) or {}).get(label, 0)


@lru_cache(maxsize=None)
def terms(text):
    lot, supplier, booking = SCHEDULE.search(text), SUPPLIER.search(text), BOOKING.search(text)
    if not (lot and supplier and booking):
        return None
    return {"lot": lot.group(1), "supplier": supplier.group(1), "desk": booking.group(1),
            "cutoff": moment(booking.group(2)), "buses": int(booking.group(3)),
            "until": moment(booking.group(4))}


def basis_points(increase, current):
    """10,000 x increase / current, halves away from zero, without floating point."""
    size = (20000 * abs(increase) + current) // (2 * current)
    return size if increase >= 0 else -size


def rupees(n):
    """Indian digit grouping: 5280000 -> INR 52,80,000."""
    digits, sign = str(abs(n)), "-" if n < 0 else ""
    head, tail = digits[:-3], digits[-3:]
    while head:
        tail = head[-2:] + "," + tail
        head = head[:-2]
    return "INR " + sign + tail


class Store:
    """All records, grouped by key and unique by id."""

    def __init__(self):
        self.rows = {name: {} for name in KEYS}
        self.groups = {name: defaultdict(dict) for name in KEYS}

    def put(self, name, row):
        """Returns False for an exact replay."""
        old = self.rows[name].get(row["id"])
        if old == row:
            return False
        if old:
            del self.groups[name][KEYS[name](old)][old["id"]]
        self.rows[name][row["id"]] = row
        self.groups[name][KEYS[name](row)][row["id"]] = row
        return True

    def get(self, name, *key, at=None):
        """Rows for this key, limited to those recorded by `at`."""
        rows = self.groups[name].get(key, {}).values()
        return [r for r in rows if at is None or moment(r["at"]) <= at]


class ScanStore(Store):
    """Baseline: no index, every lookup reads the whole table."""

    def put(self, name, row):
        if self.rows[name].get(row["id"]) == row:
            return False
        self.rows[name][row["id"]] = row
        return True

    def get(self, name, *key, at=None):
        key_of = KEYS[name]
        return [r for r in self.rows[name].values()
                if key_of(r) == key and (at is None or moment(r["at"]) <= at)]


class Case:
    """One question answered from what its viewer could see at that moment."""

    def __init__(self, store, q):
        self.store, self.q = store, q
        self.org, self.at = q["org"], moment(q["at"])
        self.task = latest(store.get("tasks", self.org, q["task"], at=self.at))
        self.allowed = False
        if self.task:
            self.room = self.task["room"]
            access = latest(store.get("access", self.org, self.room, q["viewer"], at=self.at))
            self.allowed = bool(access and access["state"] == "grant")

    def rows(self, name, *key):
        return self.store.get(name, self.org, self.room, *key, at=self.at)

    def email(self, staff):
        return next((s["email"] for s in self.store.get("staff", self.org, staff)), None)

    def is_lead(self, staff):
        return any(s["role"] == "lead" for s in self.store.get("staff", self.org, staff))

    def name(self, staff):
        return next(("%s (%s)" % (s["name"], s["role"]) for s in self.store.get("staff", self.org, staff)), staff)

    def answer(self):
        out = dict({"q": self.q["id"]}, **dict.fromkeys(GROUPS))
        if not self.allowed:
            return out
        documents = self.rows("documents")
        self.source = next((d for d in documents if d["id"] == self.task["source"]
                            and d["kind"] == "agreement" and d["status"] == "signed"
                            and moment(d["effective"]) <= self.at), None)
        self.terms = self.source and terms(self.source["text"])
        if not self.terms:
            return out
        self.documents, self.mail = documents, self.rows("mail")
        out["agreement"] = self.agreement()
        if not out["agreement"]:
            return out
        out["price"] = self.price(out["agreement"]["current"])
        out["approval"] = self.approval(out["agreement"]["current"], out["price"])
        out["followup"] = self.followup()
        out["next"] = self.next_step(out["approval"], out["followup"])
        return out

    # 1. agreement
    def agreement(self):
        series = {}
        for d in self.documents:
            if (d["kind"] == "amendment" and d["parent"] == self.source["id"]
                    and d["status"] == "signed" and moment(d["effective"]) <= self.at):
                series[d["series"]] = latest([d] + ([series[d["series"]]] if d["series"] in series else []))
        self.riders = [series[s] for s in sorted(series)]
        original = charge(self.source["text"], "fleet")
        current = original + sum(charge(d["text"], "standby vehicles") - charge(d["text"], "service credit")
                                 for d in self.riders)
        texts = [self.source["text"]] + [d["text"] for d in self.riders]
        if any(charges(text) is None for text in texts) or original <= 0 or current <= 0:
            return None  # no safe starting price, so a person has to read it
        return {"source": self.source["id"], "riders": [d["id"] for d in self.riders],
                "lot": self.terms["lot"], "desk": self.terms["desk"], "cutoff": stamp(self.terms["cutoff"]),
                "original": original, "current": current}

    # 2. price
    def quote_problem(self, d):
        """Why this quotation can't be used, or None if it can."""
        if d["parent"] != self.source["id"]:
            return "it belongs to another agreement"
        if d["lot"] != self.terms["lot"]:
            return "it is for schedule %s" % d["lot"]
        if d["status"] != "issued":
            return "it is a %s" % d["status"]
        if moment(d["effective"]) > self.at:
            return "it is not in effect yet"
        if not self.letters(d["id"]):
            return "it never arrived from " + self.terms["supplier"]
        return None

    def withdrawn(self, d):
        return d["status"] == "withdrawn" or (
            d.get("access_ends") is not None and moment(d["access_ends"]) <= self.at)

    def letters(self, quote):
        return [m for m in self.mail if quote in m["files"] and m["delivery"] == "received"
                and same_address(m["sender"], self.terms["supplier"])]

    def price(self, current):
        self.unreadable = None
        offers = [d for d in self.documents if d["kind"] == "quotation"
                  and not self.withdrawn(d) and not self.quote_problem(d)]
        if not offers:
            return None
        self.offer = max(offers, key=lambda d: (d["revision"], moment(d["at"]), d["id"]))
        text = self.offer["text"]
        if not charge(text, "fleet"):
            self.unreadable = self.offer["id"]
            return None
        annual = charge(text, "fleet") + charge(text, "dispatch")
        increase = annual - current
        return {"quote": self.offer["id"], "letter": latest(self.letters(self.offer["id"]))["id"],
                "annual": annual, "increase": increase, "bps": basis_points(increase, current),
                "year_one": annual + charge(text, "mobilisation")}

    # 3. approval
    def approval(self, current, price):
        self.policy = policy = latest(self.rows("policy"))
        if not policy:
            return None
        chat = latest(c for c in self.rows("chat", self.task["id"]) if c["writer"] == policy["vp"])
        out = {"instruction": chat and chat["id"], "paused": bool(chat and chat["text"].startswith(PAUSE)),
               "policy": policy["id"], "vp": None, "finance": None, "over_limit": False, "cleared": False}
        if price:
            votes = self.rows("signoffs", price["quote"])
            vp = latest(v for v in votes if v["by"] == policy["vp"])
            finance = latest(v for v in votes if v["by"] == policy["finance"])
            # Compared as whole numbers, so a rate just above the limit is not rounded away.
            over = (price["increase"] * 10000 > policy["max_bps"] * current
                    or price["year_one"] > policy["year_one_limit"])
            accepted = ("exception",) if over else ("approved", "exception")
            out.update(vp=vp and vp["id"], finance=finance and finance["id"], over_limit=over,
                       cleared=bool(vp and finance and vp["decision"] in accepted
                                    and finance["decision"] == "cleared"))
        return out

    # 4. followup
    def handoff(self, at):
        return latest(h for h in self.rows("handoffs", self.task["id"])
                      if h["status"] == "accepted" and moment(h["at"]) <= at)

    def owner(self, at):
        accepted = self.handoff(at)
        return accepted["to"] if accepted else self.task["owner"]

    def hold_problem(self, m):
        """Why this message did not reserve the buses, or None if it did."""
        sent = moment(m["at"])
        if m["delivery"] != "delivered":
            return {"draft": "it was never sent", "bounced": "it bounced"}.get(m["delivery"], "it was not delivered")
        if not same_address(m["to"], self.terms["desk"]):
            return "it went to %s, not the booking desk" % m["to"]
        if not m["body"].startswith("HOLD %s / " % self.terms["lot"]):
            return "its wording is not HOLD %s" % self.terms["lot"]
        # Having access is not enough: only the owner at that time or the procurement lead may ask.
        allowed = [self.owner(sent)] + ([self.q["viewer"]] if self.is_lead(self.q["viewer"]) else [])
        if not any(same_address(m["sender"], self.email(s) or "") for s in allowed):
            return "its sender was not responsible for the request then"
        if not moment(self.task["at"]) <= sent < self.terms["cutoff"]:
            return "it was sent outside the booking window"
        return None

    def followup(self):
        sent = [m for m in self.mail if not self.hold_problem(m)]
        receipt = min(sent, key=lambda m: (moment(m["at"]), m["id"]), default=None)
        due, accepted = moment(self.task["due"]), self.handoff(self.at)
        if receipt:
            state = "kept" if moment(receipt["at"]) <= due else "late"
        else:
            state = "open" if self.at <= due else "overdue" if self.at < self.terms["cutoff"] else "expired"
        return {"owner": self.owner(self.at), "handoff": accepted and accepted["id"],
                "due": stamp(due), "state": state, "receipt": receipt and receipt["id"]}

    # 5. next
    def next_step(self, approval, followup):
        done, missed = followup["receipt"] is not None, followup["state"] == "expired"
        action = ("closed" if done else "escalate" if missed
                  else "pause_contact" if approval and approval["paused"]
                  else "review_price" if approval and approval["cleared"] else "request_hold")
        ledger = latest(self.rows("reminders", self.task["id"]))
        live = ledger if ledger and ledger["status"] == "open" else None
        ring = None if done or missed else moment(self.task["due"]) - 15 * 60
        if ring is None:
            reminder = "cancel" if live else "none"
        elif not live:
            reminder = "create"
        else:
            same = live["owner"] == followup["owner"] and moment(live["due"]) == ring
            reminder = "keep" if same else "replace"
        return {"action": action, "reminder": reminder, "ring": ring and stamp(ring),
                "ledger": ledger and ledger["id"]}

    # Words for people. The supplier draft never sees a price, approval, limit or note.
    def supplier_draft(self):
        t = self.terms
        return ("To: %s\nHOLD %s / capacity request\nPlease keep %d buses available until %s India time on %s "
                "under the booking clause of our agreement. This message reserves capacity only."
                % (t["desk"], t["lot"], t["buses"], clock(t["until"]), stamp(t["until"])[:10]))

    def explain(self):
        a = self.answer()
        out = ["%s  \"%s\"" % (clock(self.at), self.q["text"])]
        if not self.allowed:
            return "\n".join(out + ["  You don't have access to this renewal."])
        if not a["agreement"]:
            return "\n".join(out + ["  We can't find a signed agreement that we can read and rely on. Please check it by hand."])
        g, p, v, f, n = (a[k] for k in GROUPS)
        owner, cutoff = self.name(f["owner"]), clock(self.terms["cutoff"])
        receipt = next((m for m in self.mail if m["id"] == f["receipt"]), None)
        buses = self.terms["buses"]
        if receipt:
            out.append("  YES, the %d buses are held until %s on %s. The desk received the request at %s [%s]."
                       % (buses, clock(self.terms["until"]), stamp(self.terms["until"])[:10], clock(moment(receipt["at"])), receipt["id"]))
        elif f["state"] == "expired":
            out.append("  NO. The %s cut-off passed with no valid request. Don't count on the %d buses." % (cutoff, buses))
        else:
            out.append("  NO, the %d buses are not reserved. A valid request must reach %s before %s."
                       % (buses, g["desk"], cutoff))
        out.append("  Responsible now: %s. Promised by %s, status %s." % (owner, clock(moment(f["due"])), f["state"]))
        out.append("  Agreement %s with riders %s: %s a year when signed, %s today."
                   % (g["source"], ", ".join(g["riders"]) or "none", rupees(g["original"]), rupees(g["current"])))
        if p:
            rate = "%s%d.%02d%%" % ("-" if p["bps"] < 0 else "", *divmod(abs(p["bps"]), 100))
            out.append("  Latest valid offer %s (email %s): %s a year, a change of %s or %s. Year one is %s with one-time mobilisation."
                       % (p["quote"], p["letter"], rupees(p["annual"]), rupees(p["increase"]), rate, rupees(p["year_one"])))
        elif self.unreadable:
            out.append("  The latest offer %s has a price we can't read. Please check it by hand." % self.unreadable)
        else:
            out.append("  There is no valid offer to compare.")
        if v:
            votes = {s["id"]: s["decision"] for s in self.rows("signoffs", p["quote"])} if p else {}
            out.append("  Price %s. Finance: %s. VP: %s. %s internal limits [policy %s]." % (
                "approved for review" if v["cleared"] else "not approved",
                votes.get(v["finance"], "no decision on this offer"), votes.get(v["vp"], "no decision on this offer"),
                "Above" if v["over_limit"] else "Within", v["policy"]))
        out.append("  Next: " + {
            "closed": "nothing more to do on the reservation. The price is a separate decision.",
            "escalate": "tell the plant lead the window was missed and look for other transport.",
            "pause_contact": "%s must resolve the VP's pause on supplier contact first." % owner,
            "review_price": "review the approved figures. The buses still need a request before %s." % cutoff,
            "request_hold": "%s should review and send the capacity request below." % owner}[n["action"]])
        out.append("  Reminder: %s%s." % (n["reminder"], " for %s, %s%s" % (
            owner, clock(moment(n["ring"])), " (already due, show it now)" if moment(n["ring"]) <= self.at else "") if n["ring"] else ""))
        if n["action"] == "request_hold":
            out.append("  Draft for review, not sent:\n    " + self.supplier_draft().replace("\n", "\n    "))
        out += ["  Not a reservation: " + t for t in self.false_holds(f["receipt"])]
        out += ["  Not a valid offer: " + t for t in self.false_offers()]
        return "\n".join(out)

    def false_holds(self, receipt):
        own = (self.email(self.q["viewer"]) or self.email(self.owner(self.at)) or "@").split("@")[1]
        for m in sorted(self.mail, key=lambda m: moment(m["at"])):
            why = self.hold_problem(m)
            if m["id"] != receipt and why and m["sender"].endswith("@" + own) and not m["to"].endswith("@" + own):
                yield "%s at %s, because %s" % (m["id"], clock(moment(m["at"])), why)

    def false_offers(self):
        """Withdrawn offers are left out completely."""
        for d in sorted(self.documents, key=lambda d: moment(d["at"])):
            if d["kind"] == "quotation" and not self.withdrawn(d) and self.quote_problem(d):
                yield "%s (revision %d), because %s" % (d["id"], d["revision"], self.quote_problem(d))


class ReminderBoard:
    """What a person would see: at most one reminder per organisation and task."""

    def __init__(self):
        self.visible = {}

    def show(self, q, answer):
        """Apply a proposal to the simulated board. Returns True if the board changed."""
        key, step = (q["org"], q["task"]), answer["next"]
        before = self.visible.get(key)
        if not step or step["ring"] is None:
            self.visible.pop(key, None)
        else:
            self.visible[key] = (answer["followup"]["owner"], step["ring"])
        return self.visible.get(key) != before


def parse(lines, path, first):
    """Many lines at once, which is much faster than one by one."""
    filled = [line for line in lines if line.strip()]
    try:
        rows = json.loads("[%s]" % ",".join(filled))
        if len(rows) == len(filled):
            return rows
    except ValueError:
        pass
    for number, line in enumerate(lines, first):  # something is wrong: find the line
        try:
            if line.strip():
                json.loads(line)
        except ValueError:
            sys.exit("%s: line %d is not valid JSON." % (path, number))
    sys.exit("%s is not valid JSON Lines." % path)


def read_file(path):
    with open(path, encoding="utf-8-sig") as lines:
        first = 1
        while True:
            batch = list(islice(lines, 500))
            if not batch:
                return
            yield from parse(batch, path, first)
            first += len(batch)


def read(folder, name):
    return read_file(Path(folder) / (name + ".jsonl"))


def load(folder, store=Store):
    records = store()
    for name in KEYS:
        for row in read(folder, name):
            records.put(name, row)
    return records


def apply_updates(store, path):
    counts = {True: 0, False: 0}
    for event in read_file(path):
        if event.get("table") not in KEYS or "row" not in event:
            sys.exit('%s: each line needs a known "table" and a "row".' % path)
        counts[store.put(event["table"], event["row"])] += 1
    return counts


def main():
    began = time.perf_counter()
    gc.disable()  # one short run that keeps every record, so there is nothing to collect
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("folder", type=Path, help="directory containing questions.jsonl")
    cli.add_argument("--out", type=Path, help="output file (default: standard output)")
    cli.add_argument("--updates", type=Path, help="records that arrive after loading (.jsonl)")
    cli.add_argument("--explain", metavar="ID", help="explain one question instead of answering all")
    cli.add_argument("--baseline", action="store_true", help="scan every table for every lookup")
    cli.add_argument("--stats", action="store_true", help="print time and memory to standard error")
    args = cli.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")

    store = load(args.folder, ScanStore if args.baseline else Store)
    if args.updates:
        counts = apply_updates(store, args.updates)
        print("updates: %d applied, %d changed nothing" % (counts[True], counts[False]), file=sys.stderr)
    loaded = time.perf_counter()
    if args.explain:
        q = next((q for q in read(args.folder, "questions") if q["id"] == args.explain), None)
        if not q:
            sys.exit("No such question: " + args.explain)
        print(Case(store, q).explain())
        print(json.dumps(Case(store, q).answer(), ensure_ascii=False))
        return
    out = args.out.open("w", encoding="utf-8", newline="\n") if args.out else sys.stdout
    for q in read(args.folder, "questions"):
        out.write(json.dumps(Case(store, q).answer(), ensure_ascii=False) + "\n")
    if args.out:
        out.close()
    if args.stats:
        done = time.perf_counter()
        print(json.dumps({"load_s": round(loaded - began, 3), "total_s": round(done - began, 3),
                          "peak_mib": round(peak_mib(), 1)}), file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as missing:
        sys.exit("File not found: %s" % missing.filename)
