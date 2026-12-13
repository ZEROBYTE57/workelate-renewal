# Team submission · Will Mira catch her bus?

**Team** Solo entry   **Members** Devisetty Lakshmi Srinivas

**AI use.** I used Claude, an AI coding assistant, to build this entry, including the code, tests and written notes. No AI model is called when the programs run.

## How to reproduce the result

- Python 3.9 or later, standard library only. No setup. Measured on Python 3.14, and tested on 3.9 and 3.11 too.
- One command for any folder that contains `questions.jsonl`:

```sh
python solve.py data/1000/shuttle --out pilot.jsonl
```

- No external model, service or cost at run time. The answer comes from fixed rules, so the same records always give the same result.
- Included outputs: `pilot.jsonl` scores 20/20 and `rollout.jsonl` scores 20/20 in `check.py`.
- The four exercises from page two of the story are solved in [practice/SOLUTION.md](practice/SOLUTION.md).

| To see | Run |
| --- | --- |
| Mira's morning, Robin, a live change and a duplicate | `python demo.py` |
| One answer in plain English | `python solve.py data/1000/shuttle --explain xadddaea77f48` |
| A changed case | `python solve.py FOLDER --updates changes.jsonl --out changed.jsonl` |
| Boundary cases and live changes | `python -m unittest` |
| The table below (about five minutes, mostly the baseline) | `python bench.py` |

An updates file holds one `{"table": "dispatch", "row": {...}}` object per line.

## One decision in plain English

**Question `xadddaea77f48`, 9:00 am.** Mira is at Gate 4 and asks where to go.

**Answer.** R017: walk to Gate 7. Your bus leaves at 9:10 am.

| Step | Evidence |
| --- | --- |
| This login belongs to one active employee, U00803 | Alias `xbe4f3cfa73f6` |
| Her latest pass is for the R017 trip | Email `x8856150b7694` |
| The approved sheet says Gate 7 | Sheet `xbc3fdffec541` |
| The boarding staff confirm Gate 7 | Marshal `x05a9ea6c97a7` |

**A record we rejected.** Email `xea79c7ace5b1` quotes pass 14, a higher number than Mira's pass 7. It was forwarded from `dispatch-chat@works.example`, and only `tickets@tamarind.example` issues passes. Following it would put Mira on the wrong bus.

**What changes through the morning**

| Time | Answer | Why |
| --- | --- | --- |
| 8:43 | Stay at Gate 4 | The sheet and the marshal agree |
| 8:52 | We're still checking your gate. Please ask the transport desk. | The new sheet says Gate 7. The old confirmation has ended and the new one hasn't arrived. |
| 8:53 | Walk to Gate 7 | The marshal confirms |
| 8:54 | Walk to Gate 7 | Same gate. The note Mira deleted is gone. |
| 9:00, 9:03 | Walk to Gate 7 | No change |

In the larger company, Robin asks the same question at 9:00 and is told to stay at Gate 4 for R070.

**Duplicates and updates.** Records are stored by ID. An exact repeat changes nothing, and the same ID with new content replaces the old record. In the demo, a marshal confirms a different gate at 9:00. Mira's answer changes at once to "We're still checking your gate."

**Privacy.** Explanations use only what the rider may see at that time. Deleted notes, later emails, other organisations and other people's mail are left out.

## Performance

13th Gen Intel Core i7-13650HX, 16 GB, Windows 11, Python 3.14. Both approaches use the same rules. The baseline reads a whole table for every lookup. The entry groups emails by address and gate records by trip.

Total time is one full run, including loading and writing. It is the median of five runs, except the long baseline, which was timed once. Peak memory is the process's peak working set, read from the operating system. Time after one update covers storing one changed gate record and answering the same question again, median of five.

| People | Approach | Total seconds | Peak memory in MiB | Time after one update | Checker points |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,000 | Baseline | 1.57 | 27.1 | 1.309 ms | 20.00/20 |
| 1,000 | Entry | 0.07 | 26.5 | 0.009 ms | 20.00/20 |
| 10,000 | Baseline | 211.65 | 86.5 | 16.982 ms | 20.00/20 |
| 10,000 | Entry | 0.54 | 77.7 | 0.009 ms | 20.00/20 |

**Read again after a change.** Only the records for that rider and trip. Answers are worked out fresh from the index, so there is no stored answer to go stale.

**What still needs human judgement**

- A missing or conflicting confirmation. The transport desk has to settle the gate.
- A login that matches two people. The program gives no answer instead of guessing.
- Whether a rider still has time to walk. The records hold no walking times, so the answer gives the gate and departure time only.
