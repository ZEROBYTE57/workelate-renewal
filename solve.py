"""Answer every shuttle question in a data folder. Python 3.9+, standard library only.

    python solve.py data/1000/shuttle --out pilot.jsonl
    python solve.py data/1000/shuttle --explain QUESTION_ID
    python solve.py data/1000/shuttle --updates changes.jsonl --out changed.jsonl

An updates file holds one {"table": "dispatch", "row": {...}} object per line.
Replaying a row that is already stored changes nothing. The same id with new
content replaces the old row.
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
TABLES = ("staff", "aliases", "mail", "dispatch", "notes")
TICKETS = "tickets@tamarind.example"
PASS_LINE = re.compile(r"Pass (\d+) \| (?:Board (\S+)|Cancel) \| (\d{4}-\d{2}-\d{2})")
NEEDED = {"sheet": "approved", "marshal": "confirmed"}


@lru_cache(maxsize=None)
def moment(text):
    """ISO timestamp with any offset -> comparable epoch seconds. None stays None."""
    if text is None:
        return None
    return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp())


def clock(seconds):
    return datetime.fromtimestamp(seconds, IST).strftime("%H:%M")


def spoken(hhmm):
    """09:10 -> 9:10 am"""
    hour, minute = hhmm.split(":")
    return "%d:%s %s" % ((int(hour) + 11) % 12 + 1, minute, "am" if int(hour) < 12 else "pm")


def address(text):
    return text.strip().lower()


def within(start, end, at):
    """Starts are inclusive. Ends, revocations and cut-offs are exclusive."""
    return start <= at and (end is None or at < end)


@lru_cache(maxsize=None)
def day_of(seconds):
    return datetime.fromtimestamp(seconds, IST).strftime("%Y-%m-%d")


class Table:
    """Rows grouped by key, unique by id."""

    def __init__(self):
        self.groups = defaultdict(list)
        self.keys = {}

    def get(self, key):
        return self.groups.get(key, ())

    def remove(self, id):
        key = self.keys.pop(id, None)
        if key is None:
            return False
        self.groups[key] = [e for e in self.groups[key] if e[0] != id]
        return True

    def put(self, id, key, entry):
        """entry[0] must be the id. Returns False for an exact replay."""
        if self.keys.get(id) == key and entry in self.groups[key]:
            return False
        self.remove(id)
        self.groups[key].append(entry)
        self.keys[id] = key
        return True


class ScanTable(Table):
    """Baseline: no index, every lookup reads the whole table."""

    def __init__(self):
        self.rows = []
        self.ids = {}

    def get(self, key):
        return [e for k, e in self.rows if k == key]

    def remove(self, id):
        if self.ids.pop(id, None) is None:
            return False
        self.rows = [(k, e) for k, e in self.rows if e[0] != id]
        return True

    def put(self, id, key, entry):
        if self.ids.get(id) == (key, entry):
            return False
        self.remove(id)
        self.rows.append((key, entry))
        self.ids[id] = (key, entry)
        return True


class Shuttle:
    def __init__(self, table=Table):
        self.staff = table()      # (org, staff)  -> (id, active, name)
        self.logins = table()     # (org, email)  -> (id, staff, start, end)
        self.addresses = table()  # (org, staff)  -> (id, email)
        self.passes = table()     # (org, email)  -> (id, number, trip, day, sent, received)
        self.board = table()      # (org, trip, day, kind) -> (id, revision, at, gate, route, ends, departure)
        self.notes = table()      # (org, staff)  -> (id, text, start, forgot)

    def apply(self, name, r):
        """Store one record. Returns True only if it changed what we know."""
        id, org = r["id"], r["org"]
        if name == "staff":
            return self.staff.put(id, (org, r["staff"]), (id, r["active"], r["name"]))
        if name == "aliases":
            email = address(r["email"])
            self.addresses.put(id, (org, r["staff"]), (id, email))
            return self.logins.put(id, (org, email),
                                   (id, r["staff"], moment(r["start"]), moment(r["end"])))
        if name == "mail":
            found = PASS_LINE.fullmatch(r["body"].split("\n", 1)[0].strip())
            if address(r["sender"]) != TICKETS or not found:
                return self.drop(self.passes, id)
            number, trip, day = found.groups()
            return self.passes.put(id, (org, address(r["to"])),
                                   (id, int(number), trip, day, moment(r["sent"]), moment(r["received"])))
        if name == "dispatch":
            if r["status"] != NEEDED.get(r["kind"]):
                return self.drop(self.board, id)
            return self.board.put(id, (org, r["trip"], r["day"], r["kind"]),
                                  (id, r["revision"], moment(r["at"]), r["gate"], r["route"],
                                   moment(r["access_ends"]), r["departure"]))
        if name == "notes":
            return self.notes.put(id, (org, r["owner"]),
                                  (id, r["text"], moment(r["start"]), moment(r["forgot"])))
        raise ValueError("Unknown table: " + name)

    @staticmethod
    def drop(table, id):
        """A row that can never be evidence. Forget an older version if there was one."""
        return table.remove(id)

    def owner(self, org, email, at):
        """The only alias row covering this address at this instant, or None."""
        rows = [a for a in self.logins.get((org, email)) if within(a[2], a[3], at)]
        return rows[0] if len(rows) == 1 else None

    def identify(self, org, login, at):
        alias = self.owner(org, address(login), at)
        if alias and any(s[1] for s in self.staff.get((org, alias[1]))):
            return alias
        return None

    def latest_pass(self, org, staff, at):
        """Highest pass sent to an address this person held when it was sent."""
        day = day_of(at)
        best = None
        for email in sorted({a[1] for a in self.addresses.get((org, staff))}):
            for mail in self.passes.get((org, email)):
                id, number, trip, when, sent, received = mail
                if when != day or sent > at or received > at:
                    continue
                if best and (number, sent, id) <= (best[0][1], best[0][4], best[0][0]):
                    continue
                alias = self.owner(org, email, sent)
                if alias and alias[1] == staff:
                    best = (mail, alias)
        return best

    def current(self, org, trip, day, kind, at):
        live = [r for r in self.board.get((org, trip, day, kind)) if within(r[2], r[5], at)]
        return max(live, key=lambda r: (r[1], r[2], r[0]), default=None)

    def answer(self, q):
        org, at = q["org"], moment(q["at"])
        out = {"q": q["id"], "identity": None, "passage": None, "decision": None, "note": None}
        login = self.identify(org, q["login"], at)
        if not login:
            return out
        staff = login[1]
        out["identity"] = {"staff": staff, "alias": login[0]}
        found = self.latest_pass(org, staff, at)
        if not found:
            return out
        mail, alias = found
        trip, day = mail[2], mail[3]
        out["passage"] = {"mail": mail[0], "alias": alias[0], "trip": trip}
        if trip is None:
            return out
        sheet = self.current(org, trip, day, "sheet", at)
        marshal = self.current(org, trip, day, "marshal", at)
        agreed = sheet and marshal and sheet[3] == marshal[3] and sheet[4] == marshal[4]
        out["decision"] = {"route": sheet[4] if sheet else None,
                           "gate": sheet[3] if agreed else None,
                           "sheet": sheet[0] if sheet else None,
                           "marshal": marshal[0] if marshal else None}
        notes = [n for n in self.notes.get((org, staff)) if within(n[2], n[3], at)]
        if notes:
            note = max(notes, key=lambda n: (n[2], n[0]))
            out["note"] = {"source": note[0], "text": note[1]}
        return out

    def explain(self, q, folder=None):
        """Plain-English answer. Built only from records the rider may see at that time."""
        a, org, at = self.answer(q), q["org"], moment(q["at"])
        lines = ["%s  %s  \"%s\"" % (clock(at), q["login"], q["text"])]
        if not a["identity"]:
            return "\n".join(lines + ["  We can't match this login to one active employee. Please ask the transport desk."])
        if not a["passage"] or not a["passage"]["trip"]:
            reason = "Your latest pass is cancelled" if a["passage"] else "We can't find a pass for you today"
            return "\n".join(lines + ["  %s. Please ask the transport desk." % reason])
        d = a["decision"]
        sheet = next((r for r in self.board.get((org, a["passage"]["trip"], day_of(at), "sheet"))
                      if r[0] == d["sheet"]), None)
        leaves = " Your bus leaves at %s." % spoken(sheet[6]) if sheet else ""
        if d["gate"] is None:
            lines.append("  %s: We're still checking your gate. Please ask the transport desk.%s"
                         % (d["route"] or "Your bus", leaves))
        else:
            here = re.search(r"Gate (\d+)", q["text"])
            move = ("Stay at" if here and int(here.group(1)) == d["gate"] else
                    "Walk to" if here else "Board at")
            lines.append("  %s: %s Gate %d.%s" % (d["route"], move, d["gate"], leaves))
        if a["note"]:
            lines.append("  Your note: " + a["note"]["text"])
        lines.append("  Why: login row %s, pass email %s, sheet %s, marshal %s" % (
            a["identity"]["alias"], a["passage"]["mail"], d["sheet"], d["marshal"] or "none available"))
        if d["gate"] is None:
            lines.append("       " + ("The sheet and the marshal disagree." if d["marshal"] and d["sheet"]
                                      else "The sheet and the marshal must both be present."))
        if folder:
            lines += ["  Not used: " + t for t in self.tempting(q, a, folder)]
        return "\n".join(lines)

    def tempting(self, q, a, folder):
        """Delivered mail that looks relevant but proves nothing. Nothing from the future."""
        org, at, staff = q["org"], moment(q["at"]), a["identity"]["staff"]
        mine = {x[1] for x in self.addresses.get((org, staff))}
        for m in read(folder, "mail"):
            if (m["org"] != org or address(m["to"]) not in mine or m["id"] == a["passage"]["mail"]
                    or moment(m["sent"]) > at or moment(m["received"]) > at):
                continue
            holder = self.owner(org, address(m["to"]), moment(m["sent"]))
            if not holder or holder[1] != staff:
                continue  # somebody else's mail: do not mention it
            found = PASS_LINE.fullmatch(m["body"].split("\n", 1)[0].strip())
            if address(m["sender"]) != TICKETS:
                yield "%s from %s: only %s issues passes" % (m["id"], m["sender"], TICKETS)
            elif not found:
                yield "%s: its first line is not a pass" % m["id"]
            elif found.group(3) != day_of(at):
                yield "%s: pass for another day" % m["id"]
            else:
                yield "%s: pass %s was replaced by a later one" % (m["id"], found.group(1))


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


def load(folder, table=Table):
    shuttle = Shuttle(table)
    for name in TABLES:
        for row in read(folder, name):
            shuttle.apply(name, row)
    return shuttle


def apply_updates(shuttle, path):
    counts = {True: 0, False: 0}
    for event in read_file(path):
        if event.get("table") not in TABLES or "row" not in event:
            sys.exit('%s: each line needs a known "table" and a "row".' % path)
        counts[shuttle.apply(event["table"], event["row"])] += 1
    return counts


def main():
    began = time.perf_counter()
    gc.disable()  # one short run that keeps every record, so there is nothing to collect
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("folder", type=Path, help="directory containing questions.jsonl")
    cli.add_argument("--out", type=Path, help="output file (default: standard output)")
    cli.add_argument("--updates", type=Path, help="records that arrive after loading")
    cli.add_argument("--explain", metavar="ID", help="explain one question instead of answering all")
    cli.add_argument("--baseline", action="store_true", help="scan every table for every question")
    cli.add_argument("--stats", action="store_true", help="print time and memory to standard error")
    args = cli.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")

    shuttle = load(args.folder, ScanTable if args.baseline else Table)
    if args.updates:
        counts = apply_updates(shuttle, args.updates)
        print("updates: %d applied, %d changed nothing" % (counts[True], counts[False]), file=sys.stderr)
    loaded = time.perf_counter()
    if args.explain:
        q = next((q for q in read(args.folder, "questions") if q["id"] == args.explain), None)
        if not q:
            sys.exit("No such question: " + args.explain)
        print(shuttle.explain(q, args.folder))
        print(json.dumps(shuttle.answer(q), ensure_ascii=False))
        return
    out = args.out.open("w", encoding="utf-8", newline="\n") if args.out else sys.stdout
    for q in read(args.folder, "questions"):
        out.write(json.dumps(shuttle.answer(q), ensure_ascii=False) + "\n")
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
