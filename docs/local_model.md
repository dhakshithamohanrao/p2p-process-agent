# The free model on your own computer

```
uv run python serve.py --local
```

You need [Ollama](https://ollama.com). The first start downloads Qwen 3.5 with 4 billion parameters (3.3 GB) into
this project's folder. Questions and data never leave the computer. An answer takes about half a minute.

The model runs on the processor on purpose. On Windows, a graphics card also reserves ordinary memory for the
whole model, and on the test computer that crashed. This way it needs about 3 GB. The start is refused if less
than 5 GB is free, because Windows then runs short for every program.

## How good is it in practice questions?

On the 40 development questions, with the same model in all rows:

| | Right | Direct | Assumption | Trick | Cannot be answered | Wrong but sounds right |
|---|---:|---:|---:|---:|---:|---:|
| First full run | **20 of 40** | 6 of 17 | 5 of 7 | 1 of 8 | 8 of 8 | 4 |
| After the fixes, 25 December 2026 | **33 of 40** | 14 of 17 | 7 of 7 | 5 of 8 | 7 of 8 | 1 |
| The model writes its own SQL, without the agent | **19 of 40** | 7 of 17 | 5 of 7 | 0 of 8 | 7 of 8 | 8 |

**This score is too friendly**, because the same 40 questions showed what to fix. With so few questions the true
value is also uncertain: the 95% interval for the last version is 70% to 92%. On 80
new questions, the agent got **58%** right: see the [fair test](fair_test.md).

**Is the comparison fair?** The SQL version gets the same definitions and the same list of gaps, but it was not
improved on these questions, and the agent was. That favours the agent. A plain "the data cannot answer this
question" counts as a refusal, even if the model forgot to mark it. This rule gave the SQL version 3 more points and
the agent none.

**Runs differ a little.** This is one complete run with the final code. An earlier version of this page said 34 of 40 and
no convincing mistake. In that run, two questions had been repeated after a fix. In the complete run, one answer failed
the number check, and one compared the wrong period and still sounded right. Result IDs are random, and that is
enough to change an answer. The fair test therefore asked everything three times.

A right score means that the right number or refusal is there. It does not mean that every sentence is good: some
answers are clumsy, and in one the model mixed up two studies.

## What made the difference

The first version answered four questions wrongly with full confidence. A better prompt helped, but these rules
in code did more. They work for every model:

- **Filters:** if a question names one vendor, group or spend area, code sets that filter. If a named month is
  missing, the plan goes back. An answer for all items can no longer pass as an answer for one group.
- **Caveats:** code adds the like-for-like range, the verdict, the assumed payment term, and the note that recent orders
  had less time.
- **No claims of cause:** a comparison may show a difference. A sentence that says "cause" is sent back.
- **Numbers:** the model sees the exact list of references. If it types a number itself, the number counts only if it
  is exactly one displayed value of the results. Then it gets that evidence. All others are rejected.
- **One bad sentence:** on the last try, code keeps the sentences that have evidence and drops the others.

It is still weak at trick questions: 5 of 8 are right. When it fails, it nearly always says that it has no answer.
