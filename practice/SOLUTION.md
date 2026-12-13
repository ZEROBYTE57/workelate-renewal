# The four exercises · Solution

Solo entry by Devisetty Lakshmi Srinivas.

**AI use.** I used Claude, an AI coding assistant, to build this entry, including the code, tests and written notes. No AI model is called when the programs run.

All four pass the checker at both sizes. Python 3.9 or later, standard library only, no model or service at run time.

```sh
python demo.py                                             # all four on route R017
python solve.py people data/1000 --out output/people-1000.jsonl
python solve.py rush data/10000 --workers 20 --out output/rush-10000-20workers.jsonl
python -m unittest
```

Replace `people` with `memory`, `context` or `rush`. Any folder with the same files works. Checked outputs are in `output/`.

## Decisions

**01 Who should Dev contact?** Look only at active members of Dev's organisation and route, apply the role, then compare full names. One result is a match. Two or more means ask, so "Priya Rao" on R017 gets "the marshal or the rider?". If the account is deactivated after the preview, the next lookup finds nobody.

**02 What should Chief remember?** Two clocks decide the answer. The plan time picks which facts applied. The request time decides what may still be shown. The cache stores fact IDs without their text, and every hit is checked again for deletions. At 8:58 Mira sees Gate 4 for 8:43, without the deleted note.

**03 Can Dev print the new sign?** Remove blocks Dev can't read, then take the highest approved sheet and the highest confirmed marshal check. Print only if both exist and agree. Guides fill the remaining budget, cheapest topic first, which always fits the most topics.

**04 Can everyone get the update in time?** Each person is one job however many triggers arrive. People who opened the page go first. Failed attempts retry after two seconds, and the worker serves someone else during the wait.

- With 10,000 people, not everyone can get a full update in five minutes. The most that 24 workers can fit is 4,793, worked out from total worker time. The schedule reaches that number.
- After the opened pages, full updates go first to people on hold, because they most need a reason.
- **The trade-off.** Using all the time gives more people an explanation, but the last update lands at exactly 300 seconds. The baseline finishes at 188.6 seconds with 1,960 full updates.

| People | Workers | Full updates | p95 | Last finish |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 24 | 980 of 980 | 47.6 s | 50.4 s |
| 10,000 | 24 | 4,793 of 9,800 | 276.0 s | 300.0 s |
| 10,000 | 20 (live change) | 3,530 of 9,800 | 271.2 s | 300.0 s |
| 10,000 | 24, baseline: full only for opened pages | 1,960 of 9,800 | 182.8 s | 188.6 s |

These are simulated times. Building the 10,000-person schedule takes about 0.12 seconds and 30 MiB.

## Measured scaling

Intel Core i7-13650HX, 16 GB, Windows 11, Python 3.14. The baseline reads every row for every lookup. Warm p95 covers five passes over all queries.

| Exercise | People | Approach | Load | Total | Warm p95 | Rows per lookup | Peak memory |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| people | 1,000 | Baseline | 0.035 s | 0.047 s | 116 µs | 1,060 | 21.8 MiB |
| people | 1,000 | Entry | 0.035 s | 0.037 s | 15 µs | 52 | 22.0 MiB |
| people | 10,000 | Baseline | 0.056 s | 1.07 s | 1,286 µs | 10,600 | 31.8 MiB |
| people | 10,000 | Entry | 0.064 s | 0.091 s | 37 µs | 52 | 31.8 MiB |
| memory | 1,000 | Baseline | 0.029 s | 0.25 s | 244 µs | 1,060 | 23.6 MiB |
| memory | 1,000 | Entry | 0.032 s | 0.042 s | 1.8 µs | 2 | 24.0 MiB |
| memory | 10,000 | Baseline | 0.067 s | 23.3 s | 2,611 µs | 10,600 | 49.2 MiB |
| memory | 10,000 | Entry | 0.060 s | 0.15 s | 2.1 µs | 2 | 51.4 MiB |
| context | 1,000 | Baseline | 0.032 s | 0.036 s | 113 µs | 1,037 | 22.4 MiB |
| context | 1,000 | Entry | 0.030 s | 0.031 s | 18 µs | 50 | 22.5 MiB |
| context | 10,000 | Baseline | 0.067 s | 0.28 s | 1,415 µs | 10,361 | 37.2 MiB |
| context | 10,000 | Entry | 0.069 s | 0.075 s | 26 µs | 50 | 37.1 MiB |

The warm memory figure is measured with the cache filled.

## If the inputs doubled overnight

The lookups would stay about the same, because each one reads a single route. The rush would not fit. Twice as many opened pages need 40 workers to meet the two-minute deadline. With 24, the program refuses to produce a schedule that would miss it.

## Three-minute walkthrough

1. **0:00** Run `python demo.py`. Show the two Priya Raos and the question Chief asks.
2. **0:40** Deactivate the matched marshal. The match disappears.
3. **1:00** Compare Mira's answers at 8:53, 8:54 and 8:58. Gate history stays and the deleted note doesn't come back.
4. **1:40** Show the sign for R017, with two proof records and 796 of 800 units used. Then show a route on hold.
5. **2:10** Run the rush with 24 and then 20 workers. Explain the ceiling and the trade-off.
6. **2:50** Run the checker on one output.
