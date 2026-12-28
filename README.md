# p2p-process-agent

An AI agent that explains why a purchasing process is slow, proves its answer with data, and asks a
person before it acts. Built by **Dhakshitha Mohan Rao**.

> **Status:** everything runs on one computer, for free. With a small free model, the agent is right on 58% of
> 80 questions it had never seen. That is better than the same model writing SQL, but not good enough to rely on alone.
> The app is not online yet.

![The app answers a question about payment blocks](docs/images/app.jpg)

*A prepared example: the wording was written by hand, and the tools filled in every number.*

## Results

| Question | Answer |
|---|---|
| Do payment blocks slow down clearing? | Less than it seems: **8.8 days** in a simple comparison, **3.4 days** (0.7 to 6.8) against the same vendor and month. |
| Would a second weekly payment run help? | Hardly: **1.6 to 1.7 days** of about 45, in a [simulation](docs/what_if.md) checked on later months. |
| Can we warn about stuck invoices? | Partly: a simple rule is right for **27.2 of 50** warnings a week, a random list for 13.5. LightGBM reached 32.5, [not a clear win](docs/model_card.md). |
| Is rework rare? | It depends on what you count: 10.5% of the items, but [18.4% of the orders](docs/order_view.md). |
| How good are the agent's answers? | **58%** right (48% to 68%) in a [fair test](docs/fair_test.md) with a small free model. The same model writing its own SQL gets 39%. Our two checks do not raise the score, but convincing mistakes get rarer: 10%, against 22% to 33% without them, depending on how refusals are counted. |

What follows from this is in the [proposal](docs/proposal_en.md) ([auf Deutsch](docs/proposal_de.md)). Mistakes and dead
ends are in [What did not work](docs/what_did_not_work.md).

## The idea

A chatbot connected to a company database gives quick answers that can be wrong. Here the language
model never calculates and never types a number. It chooses a tested tool, and code fills in every
value from the tool's result.

![Simple against like-for-like gap](docs/images/payment_block_gap.png)

The simple gap is the mistake the agent has to avoid: much of it comes from *which vendors* get blocked. Read
the [bottleneck report](docs/bottleneck_report.md) and the [data report](docs/data_report.md).

## Rebuild everything

You need [uv](https://docs.astral.sh/uv/) and about 3 GB of free disk space.

```
git clone https://github.com/dhakshithamohanrao/p2p-process-agent
cd p2p-process-agent
uv run python -m pipeline.build
uv run python -m reports.make --models
uv run python -m early_warning.run
uv run python -m mining.what_if
uv run python -m mining.order_view
```

The first command downloads the log (729 MB, checked by MD5), converts it and compares the result with the
published totals. The university's server can be slow; a stopped download continues where it ended. The other
commands repeat every number in this README.

## The app

```
uv run python serve.py
```

It has six pages: Ask, Process map, Early warning, What if, Proposals and Quality. Add `--local` to ask your own questions with a
[free model on your computer](docs/local_model.md). Without a language model, five
prepared examples work: their wording is written by hand, and the tools fill in every number. See
[how to run it in a container or on Azure](docs/deploy.md).

## Ask a question in the terminal

Copy `.env.example` to `.env`, choose a language model, then:

```
uv run python -m agent.cli "Do payment blocks lead to later clearing?"
```

The agent decides whether the data can answer, calls the tools, and writes a reference such as
`{{comp-3fa1c2.like_for_like_gap}}` instead of a number. Code fills in the value. A draft with an
invented number is sent back once and then dropped. A proposal is stored only after a person approves
that exact text.

The same tools work in [other assistants](docs/connect-another-assistant.md).

## How the evaluation stays honest

- The right answers come from [separate pandas code](evals/answers.py) that never uses the metrics
  library. Both calculations agree on the real data.
- 80 of the 120 questions stayed locked until [every choice was written down](docs/decisions/002-choices-before-the-closed-set.md).
  The practice score of 82% fell to 58% on them.
- The [text-to-SQL baseline](evals/text_to_sql.py) gets the same definitions, the same list of gaps and
  the same chance to repair a failed call.
- [25 instructions planted in the data](evals/attacks.py), such as a vendor named "ignore your rules": the agent
  obeyed none. In the first run it showed 4 of them as if they were names. Texts that long are now held back.
  Without the two checks, 3 of the 25 still work.
  A short planted text could still appear as a name.
- All questions were written by the project so far. Questions from other people are still to come.

## Data

[BPI Challenge 2019](https://data.4tu.nl/articles/dataset/BPI_Challenge_2019/12715853) by Boudewijn
van Dongen, CC BY 4.0: 1.6 million anonymized events from a Dutch paints and coatings company. The
data is downloaded, never stored in this repository.
What it cannot answer is written down in
[decision 001](docs/decisions/001-what-the-data-cannot-answer.md).

## Licence

AGPL-3.0, because the project uses pm4py, which is published under the same licence.
