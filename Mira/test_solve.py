"""Boundary cases and live changes.  python -m unittest"""
import json
import random
import unittest
from pathlib import Path

from solve import ScanTable, Shuttle, load, parse, read

PILOT = Path(__file__).parent / "data/1000/shuttle"
DAY = "2026-12-14T"


def t(hhmm):
    return DAY + hhmm + "+05:30"


class Small(unittest.TestCase):
    """One rider, one bus, built by hand."""

    def setUp(self):
        self.s = Shuttle()
        self.put("staff", id="s1", staff="U1", name="Mira Sen", active=True)
        self.alias("a1", "U1", "mira@x.example")
        self.mail("m1", 2, "BUS", "08:40")
        self.post("d1", "sheet", 1, 4)
        self.post("d2", "marshal", 1, 4)

    def put(self, table, **row):
        return self.s.apply(table, dict({"org": "TW"}, **row))

    def alias(self, id, staff, email, start="00:00", end=None, org="TW"):
        return self.put("aliases", id=id, org=org, staff=staff, email=email, start=t(start), end=end and t(end))

    def mail(self, id, number, trip, sent, received=None, to="mira@x.example", sender="tickets@tamarind.example"):
        what = "Board " + trip if trip else "Cancel"
        return self.put("mail", id=id, sender=sender, to=to, sent=t(sent), received=t(received or sent),
                        body="Pass %d | %s | 2026-12-14\nhello" % (number, what))

    def post(self, id, kind, revision, gate, at="08:00", ends=None, status=None, trip="BUS"):
        return self.put("dispatch", id=id, trip=trip, route="R1", day="2026-12-14", at=t(at), revision=revision,
                        kind=kind, status=status or {"sheet": "approved", "marshal": "confirmed"}[kind],
                        gate=gate, access_ends=ends and t(ends), departure="09:10")

    def ask(self, at="09:00", login="mira@x.example"):
        return self.s.answer({"id": "q", "org": "TW", "login": login, "at": t(at), "text": ""})

    def gate(self, at="09:00"):
        return self.ask(at)["decision"]["gate"]

    def test_login_ignores_case_and_respects_interval(self):
        self.alias("a1", "U1", "mira@x.example", "08:00", "09:00")
        self.assertIsNotNone(self.ask("08:59", "MIRA@X.example")["identity"])
        self.assertIsNone(self.ask("09:00")["identity"])  # ends are exclusive

    def test_two_owners_or_inactive_staff_means_no_answer(self):
        self.put("staff", id="s1", staff="U1", name="Mira Sen", active=False)
        self.assertEqual([None] * 4, list(self.ask().values())[1:])
        self.setUp()
        self.alias("a2", "U2", "mira@x.example")
        self.assertIsNone(self.ask()["identity"])

    def test_mail_belongs_to_whoever_held_the_address_when_sent(self):
        self.alias("a2", "U2", "old@x.example", "00:00", "08:30")
        self.alias("a3", "U1", "old@x.example", "08:30")
        self.mail("m2", 9, "OTHER", "08:29", "08:45", to="old@x.example")
        self.assertEqual("m1", self.ask()["passage"]["mail"])
        self.mail("m3", 10, "OTHER", "08:30", "08:45", to="old@x.example")
        self.assertEqual({"mail": "m3", "alias": "a3", "trip": "OTHER"}, self.ask()["passage"])

    def test_mail_in_transit_is_invisible(self):
        self.mail("m2", 9, "OTHER", "08:59", "09:04")
        self.assertEqual("m1", self.ask("09:03")["passage"]["mail"])
        self.assertEqual("m2", self.ask("09:04")["passage"]["mail"])

    def test_pass_number_is_numeric_and_cancellation_keeps_proof(self):
        self.mail("m2", 10, None, "08:41")
        a = self.ask()
        self.assertEqual("m2", a["passage"]["mail"])
        self.assertEqual([None] * 3, [a["passage"]["trip"], a["decision"], a["note"]])

    def test_gate_needs_both_records_to_agree(self):
        self.assertEqual(4, self.gate())
        self.post("d3", "sheet", 2, 7, at="08:52")
        self.assertEqual((4, None), (self.gate("08:51"), self.gate("08:52")))
        self.post("d4", "marshal", 2, 7, at="08:53")
        self.assertEqual((None, 7), (self.gate("08:52"), self.gate("08:53")))

    def test_expired_access_is_removed_before_ranking(self):
        self.post("d3", "marshal", 9, 7, ends="08:54")
        self.assertEqual((None, 4), (self.gate("08:53"), self.gate("08:54")))

    def test_other_organisation_and_drafts_are_ignored(self):
        self.put("dispatch", id="z", org="ZZ", trip="BUS", route="R1", day="2026-12-14", at=t("08:00"), revision=99,
                 kind="sheet", status="approved", gate=1, access_ends=None, departure="09:10")
        self.post("d3", "sheet", 50, 1, status="draft")
        self.assertEqual(4, self.gate())

    def test_forgotten_note_disappears_at_that_minute(self):
        self.put("notes", id="n", owner="U1", text="secret kiosk", start=t("08:41"), forgot=t("08:54"))
        self.assertEqual("secret kiosk", self.ask("08:53")["note"]["text"])
        self.assertIsNone(self.ask("08:54")["note"])
        q = {"id": "q", "org": "TW", "login": "mira@x.example", "at": t("08:54"), "text": ""}
        self.assertNotIn("kiosk", self.s.explain(q))

    def test_duplicate_is_ignored_and_new_content_replaces(self):
        self.assertFalse(self.post("d2", "marshal", 1, 4))
        self.assertTrue(self.post("d2", "marshal", 1, 5))
        self.assertIsNone(self.gate())
        self.assertTrue(self.post("d2", "marshal", 1, 4, status="pending"))  # no longer evidence
        self.assertIsNone(self.ask()["decision"]["marshal"])
        self.assertFalse(self.post("d2", "marshal", 1, 4, status="pending"))


class Pilot(unittest.TestCase):
    def test_a_broken_line_is_named(self):
        self.assertEqual([{"a": 1}, {"a": 2}], parse(['{"a": 1}\n', "\n", '{"a": 2}'], "f", 1))
        for lines in (['{"a": 1}\n', "{oops\n"], ['{"a": 1}\n', '{"a": 2}, {"a": 3}\n']):
            with self.assertRaisesRegex(SystemExit, "line 8"):
                parse(lines, "f", 7)

    def test_row_order_and_repeats_do_not_matter(self):
        questions = list(read(PILOT, "questions"))
        plain = load(PILOT)
        mixed, rows = Shuttle(), [(n, r) for n in ("notes", "mail", "dispatch", "aliases", "staff") for r in read(PILOT, n)]
        random.Random(1).shuffle(rows)
        for name, row in rows + rows[:500]:
            mixed.apply(name, row)
        for q in questions:
            self.assertEqual(json.dumps(plain.answer(q)), json.dumps(mixed.answer(q)))

    def test_baseline_gives_the_same_answers(self):
        fast, slow = load(PILOT), load(PILOT, ScanTable)
        for q in list(read(PILOT, "questions"))[::40]:
            self.assertEqual(fast.answer(q), slow.answer(q))


if __name__ == "__main__":
    unittest.main()
