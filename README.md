# Two WorkElate problems, answered from the records

In each problem, someone needs a clear answer quickly, the company's records disagree, and a wrong answer has a real cost. Each solution is a small Python program that says what the records prove, what to do next, and which record backs each claim.

Solo work by Devisetty Lakshmi Srinivas.

| | [Are the 12 buses booked?](Renewal) | [Will Mira catch her bus?](Mira) |
| --- | --- | --- |
| Who asks | Leena, who buys transport, at 4:12 pm | Mira, waiting at Gate 4 at 9:00 am |
| Deadline | The supplier releases the buses at 5 pm | Her bus leaves at 9:10 am |
| Why it's hard | Six messages look like a booking, and none is valid | 29 active people share her name, and her email shows the old gate |
| The answer | No at 4:12. Yes at 4:48. | Walk to Gate 7 |
| See it | **[Demo](https://zerobyte57.github.io/workelate-renewal/)** | **[Demo](https://zerobyte57.github.io/workelate-renewal/mira.html)** |
| Details | [Solution note](Renewal/SUBMISSION.md) | [Solution note](Mira/SUBMISSION.md), [four practice parts](Mira/practice/SOLUTION.md) |

## Run them

Python 3.9 or later, with nothing to install.

```sh
python Renewal/demo.py          # Leena's afternoon, 4:12 to 5:01 pm
python Mira/demo.py             # Mira's morning, Robin and a live change
python Mira/practice/demo.py    # the four practice parts
```

Each folder's README has the commands for one explained answer, a new data folder, a changed case, the official checker and the tests.

## Results

| Problem | People | Checker | Total time | Simple version that rereads every table |
| --- | ---: | ---: | ---: | ---: |
| The 12 buses | 1,000 | 20/20 | 0.04 s | 0.07 s |
| The 12 buses | 10,000 | 20/20 | 0.15 s | 3.22 s |
| Mira's bus | 1,000 | 20/20 | 0.07 s | 1.57 s |
| Mira's bus | 10,000 | 20/20 | 0.54 s | 211.65 s |

## What both programs do

1. **Check who is asking**, before reading anything else.
2. **Use only what that person could see then.** Later, deleted or withdrawn records and other companies' data are left out.
3. **Accept a record only if it counts as proof**: the right sender, status and version.
4. **Name one next step**, or say the records don't settle it.

No answers are stored, so a live change can't leave an old one behind. An exact repeat changes nothing. Nothing is ever sent, signed or booked.

I used Claude, an AI coding assistant, to build this work, including the code, tests and written notes. No AI model is called when the programs run.

The challenge text, data, PDFs, `starter.py` and the `check.py` files come from the WorkElate participant kit. All people, companies and records are fictional.
