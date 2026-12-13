# Will Mira catch her bus?

A command-line assistant that tells each employee which gate their shuttle leaves from. It works out who is asking, finds their real pass, and only names a gate when the approved sheet and the boarding staff agree. Every answer lists the records behind it.

**[Open the demo](https://zerobyte57.github.io/workelate-renewal/mira.html)** · [Solution note](SUBMISSION.md) · [The four practice parts](practice/SOLUTION.md) · [The challenge](CHALLENGE.md) · [Both problems](../README.md)

## Run it

Python 3.9 or later, with nothing to install. Run these inside the `Mira` folder.

```sh
python demo.py                                                        # Mira's morning, Robin and a live change
python practice/demo.py                                               # the four practice parts
python solve.py data/1000/shuttle --explain xadddaea77f48             # one answer with its evidence
python solve.py data/1000/shuttle --out pilot.jsonl                   # every question in a folder
python solve.py FOLDER --updates changes.jsonl --out changed.jsonl    # a changed case
python check.py shuttle 1000 pilot.jsonl                              # the official checker
python -m unittest                                                    # 13 tests, plus 9 in practice/
```

## Results

| People | Checker | Total time | Simple version that rereads every table |
| ---: | ---: | ---: | ---: |
| 1,000 | 20/20 | 0.07 s | 1.57 s |
| 10,000 | 20/20 | 0.54 s | 211.65 s |

All four practice parts pass the kit's checker at both sizes.

## How it works

1. **Person.** The login must belong to exactly one active employee at that moment. In the larger company, 29 people are called Mira Sen.
2. **Pass.** Only the ticket office's address counts, and the highest pass number wins.
3. **Gate.** The latest approved sheet and the latest confirmation from boarding staff must agree. Otherwise the rider is sent to the transport desk.
4. **Note.** A personal note is shown only until the rider deletes it.

No answer is stored, so a live change can't leave an old one behind. An exact repeat changes nothing.

## Files

| File | Purpose |
| --- | --- |
| `solve.py` | The solution |
| `demo.py` | The morning, a duplicate and a live change in the terminal |
| `build_demo.py`, `demo_template.html` | Rebuild the demo page in `docs/` from solver output |
| `bench.py`, `measure.py` | Time and memory measurements |
| `test_solve.py` | Tests |
| `pilot.jsonl`, `rollout.jsonl` | Answers for 1,000 and 10,000 people |
| `practice/` | The four practice parts, with their own solver, tests and outputs |

The challenge text, data, PDF, `starter.py` and the `check.py` files come from the WorkElate participant kit. All people, companies and records are fictional.
