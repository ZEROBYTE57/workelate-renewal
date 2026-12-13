# Team submission · Are the 12 buses booked?

**Team** Solo entry   **Members** Devisetty Lakshmi Srinivas

**AI use.** I used Claude, an AI coding assistant, to build this entry, including the code, tests and written notes. No AI model is called when the programs run.

## How to reproduce the result

- Python 3.9 or later, standard library only. No setup. Measured on Python 3.14, and tested on 3.9 and 3.11 too.
- One command for any folder that contains `questions.jsonl`:

```sh
python solve.py data/1000/renewal --out pilot.jsonl
```

- No external model, service or cost at run time. The answer comes from fixed rules, so the same records always give the same result.
- Included outputs: `pilot.jsonl` scores 20/20 and `rollout.jsonl` scores 20/20 in `check.py`.

| To see | Run |
| --- | --- |
| The Pune afternoon, stop by stop | `python demo.py` |
| One answer in plain English | `python solve.py data/1000/renewal --explain x29e267e6f08b` |
| A changed case | `python solve.py FOLDER --updates changes.jsonl --out changed.jsonl` |
| Boundary cases and live changes | `python -m unittest` |
| The table below | `python bench.py` |

An updates file holds one `{"table": "mail", "row": {...}}` object per line.

## One decision in plain English

**Question `x29e267e6f08b`, 4:12 pm.** Leena asks whether anyone has secured the buses, what changed and what to do now.

**Answer.** No, the 12 buses are not reserved. Arjun Mehta is still responsible and the 3:30 promise is overdue. A request must reach `pune.nights@copperleaf.example` before 5 pm. Arjun or Leena should review and send the capacity request now. It does not commit the company to a price.

**The price.** The supplier's 8% covers the fleet charge only. With the mandatory dispatch desk, the increase is 10%.

| | Yearly cost | Evidence |
| --- | ---: | --- |
| Originally signed | INR 48,00,000 | Agreement `xe0bab9171b00` |
| Paid today | INR 52,80,000 | Rider B `xf193cf1f065f` |
| Latest valid offer | INR 58,08,000 | Quote `xd45d4a1e193d`, email `x644f190f879f` |
| Year one, with one-time mobilisation | INR 59,28,000 | Same quote |

Finance cleared this version (`x31a1fa36f089`). The VP put it on hold (`x89062471f7b3`), so nobody can agree to the price yet.

**A record we rejected.** Email `x4c1a9cfbfebc` was delivered to the right desk with the right wording at 3:48 pm. It came from Kavya Rao, the internal analyst, who never owned the task. The agreement only accepts a request from the assigned buyer or the procurement lead. The other five attempts were a draft, a bounce, the wrong wording, the wrong schedule code and the wrong address.

**What changes next**

| Time | Change | Next step |
| --- | --- | --- |
| 4:24 | Nisha Paul accepted the handoff at 4:20 | Nisha sends the request. Replace the reminder. |
| 4:36 | A cheaper offer arrived, up 4.09% | Still send the request |
| 4:43 | Finance and the VP approved that offer | Review the price. The buses are still not held. |
| 4:48 | Nisha's request `x1621e74b446a` was delivered at 4:47 | Reservation closed, late. Cancel the reminder. |
| 5:01 | Nothing | Still closed |

**Duplicates.** Records are stored by ID, so an exact repeat changes nothing. Replaying a question gives the same proposal, and the simulated board keeps one reminder per organisation and task.

**Privacy.** Access is checked before anything else is read. Later events, other organisations and withdrawn quotes never reach the explanation. The supplier draft contains the desk, schedule code, number of buses and dates. A test checks that it has no prices, limits or approvals.

## Performance

13th Gen Intel Core i7-13650HX, 16 GB, Windows 11, Python 3.14. Both approaches use the same rules. The baseline reads a whole table for every lookup. The entry groups records by organisation and room.

Total time is one full run, including loading and writing, median of five. Peak memory is the process's peak working set, read from the operating system. Time after one update covers storing one changed quote and answering the same question again, median of five.

| People | Approach | Total seconds | Peak memory in MiB | Time after one update | Checker points |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,000 | Baseline | 0.07 | 23.0 | 0.127 ms | 20.00/20 |
| 1,000 | Entry | 0.04 | 23.4 | 0.036 ms | 20.00/20 |
| 10,000 | Baseline | 3.22 | 40.9 | 0.937 ms | 20.00/20 |
| 10,000 | Entry | 0.15 | 44.1 | 0.034 ms | 20.00/20 |

**Read again after a change.** Only the changed record's group. Answers are worked out fresh from the index, so there is no stored answer to go stale.

**What still needs human judgement**

- Sending the request, resolving a pause and agreeing to a price. The program only proposes.
- Contract wording. The parser expects the printed layouts in this dataset. If it can't read the signed agreement or a price line, it returns null and asks for a manual check. It never skips a line, because that would understate the price.
- An agreement with no valid offer. The guide doesn't define this case, so the price is null and approval stays uncleared.
