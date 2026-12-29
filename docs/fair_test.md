# The fair test

80 questions that nobody had used to build or improve the agent, three systems with the same small free model, and three
rounds: 720 answers. All rules were [written down first](decisions/002-choices-before-the-closed-set.md).

| | Right (95% interval) | Direct | Assumption | Trick | Cannot be answered | Wrong but sounds right |
|---|---:|---:|---:|---:|---:|---:|
| **Full agent** | **58%** (48% to 68%) | 59% | 62% | 27% | 84% | **10%** |
| Tools without the two checks | 56% (45% to 66%) | 72% | 82% | 35% | 25% | 33% |
| The model writes its own SQL | 39% (29% to 50%) | 26% | 41% | 8% | 92% | 26% |

## What it shows

- **The agent beats text-to-SQL** by 19 points (8 to 30).
- **The checks do not clearly raise the score:** plus 2 points, and the interval goes from -10 to 14. What they change is the
  kind of mistake. Convincing wrong answers fall from 33% to 10% by the fixed rule, and from 22% to 10% if read by hand
  (see below).
- **The checks have a price.** With them, the agent wrongly refuses 25% of the questions it could answer. Without them,
  it is 3%. On questions with an answer, the version without checks is right more often (64% against 51%).
- **The practice score was too friendly:** 82% there, 58% here.
- **It is not good enough to rely on alone.** Trick questions are the weakest point, with 27%.

In English 54% were right, in German 70%. The two groups hold different questions, so this does not compare the languages.

## Where our scoring rule was too strict

An answer counts as a refusal if the model marks it, or if it starts with "The data cannot answer this question". Without
the checks, the model often refused in other words, such as "The results cannot answer why ...", and forgot the mark.
The rule was fixed before the test, so the table keeps it. We read those answers after the test:

- 14 answers without the checks and 4 with SQL were in fact correct refusals. Counted that way, the version without checks
  has **62%**, the agent 58% and SQL 40%. The agent is then 4 points *behind* the version without checks (-14 to 7) and
  still 18 points ahead of SQL (6 to 29).
- Another 12 without the checks, 2 with SQL and 1 of the agent were wrong refusals that do not sound like an answer.
  Convincing mistakes are then 22% without the checks, 24% with SQL and 9% with the agent.

So the two checks do not make this small model right more often. They make it wrong in a less dangerous way.

## What went wrong

Mistakes of the full agent, of 240 answers:

| Mistake | Answers |
|---|---:|
| Refused although the data has the answer | 47 |
| Gave no answer, because the text failed the checks or a tool had no result | 31 |
| Wrong number, for example for all items instead of one group | 11 |
| Wrong or missing like-for-like gap | 10 |
| Answered although the data cannot | 2 |

Many wrong refusals share one reason: the model reads "how long is the wait until clearing" as a question about
late payment, and then says that payment terms are missing.

## 20 extra questions about the later features

These came after the first 120, so they are reported apart. The full agent answered each once, on 29 December 2026, and got
**8 of 20** right:

| About | Right |
|---|---:|
| Early warning | 7 of 10 |
| What-if simulation | 1 of 5 |
| Whole orders instead of items | 0 of 5 |

Four of the mistakes sounded right. Two of them gave the share of *items* with a price or quantity change (13%) when the
question was about *orders* (18%). The simulation itself works, but the small model often cannot put its result into a
sentence that passes the checks, or refuses. For these two topics, use the What if page and the
[order view](order_view.md) instead of asking the agent.

## How it ran

The answers were collected on 25 and 28 December 2026. The run stopped three times, twice because the computer ran
short of disk space or memory and once because it was shut down or paused. Each time it continued with the next missing answer. No answer was repeated,
and the code did not change. The median answer took 32 seconds with the agent, 36 without the checks and 22 with SQL.
Other programs were running at the same time, so the times are rough.

## Limits

- The project wrote all questions itself. Questions from other people are still missing.
- Only one small model was tested. A larger one may do better, but that costs money or needs a better computer.
- The agent was improved on 40 practice questions, the SQL version was not.
- These 80 questions are now used up. If the agent is improved with them, a new fair score needs new questions.

All answers are in [evals/results](../evals/results), in the files that start with `closed`.
