# Are the 12 buses booked?

A command-line assistant that reads a company's emails, agreements, approvals and handoffs, then tells Leena whether her 12 night-shift buses are really reserved, what the price increase really is, and what to do next. Every claim cites the record that proves it.

**[Open the demo](https://zerobyte57.github.io/workelate-renewal/)** · [Submission note](SUBMISSION.md) · [The challenge](CHALLENGE.md) · [Both problems](../README.md)

## Run it

Python 3.9 or later, with nothing to install. Run these inside the `Renewal` folder.

```sh
python demo.py                                                        # the afternoon, 4:12 to 5:01 pm
python solve.py data/1000/renewal --explain x29e267e6f08b             # one answer with its evidence
python solve.py data/1000/renewal --out pilot.jsonl                   # every question in a folder
python solve.py FOLDER --updates changes.jsonl --out changed.jsonl    # a changed case
python check.py renewal 1000 pilot.jsonl                              # the official checker
python -m unittest                                                    # 17 tests
```

## Results

| People | Checker | Total time | Simple version that rereads every table |
| ---: | ---: | ---: | ---: |
| 1,000 | 20/20 | 0.04 s | 0.07 s |
| 10,000 | 20/20 | 0.15 s | 3.22 s |

Memory use, update times and the test machine are in the [submission note](SUBMISSION.md).

## How it works

1. **Access first.** If the person asking can't see the renewal, nothing else is read.
2. **Only what was known then.** Records from later, from other organisations or already withdrawn are left out.
3. **Booking and price are separate.** A valid request holds the buses without agreeing to the new price.
4. **A booking needs proof.** The request must be delivered to the right desk, with the right wording, from the person responsible, before 5 pm.
5. **No stored answers.** Records are indexed by organisation and room, and each answer is worked out fresh. An exact repeat changes nothing.

Nothing is ever sent, signed or booked. The program only proposes the next step.

## Files

| File | Purpose |
| --- | --- |
| `solve.py` | The solution |
| `demo.py` | The afternoon, a duplicate and a live change in the terminal |
| `build_demo.py`, `demo_template.html` | Rebuild the demo page in `docs/` from solver output |
| `bench.py`, `measure.py` | Time and memory measurements |
| `test_solve.py` | Tests |
| `pilot.jsonl`, `rollout.jsonl` | Answers for 1,000 and 10,000 people |

The challenge text, data, PDF, `starter.py` and `check.py` come from the WorkElate participant kit. All people, companies and records are fictional.
