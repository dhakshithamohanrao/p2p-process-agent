# p2p-process-agent

An AI agent that explains why a purchasing process is slow, proves its answer with data, and asks a
person before it acts. Built by **Dhakshitha Mohan Rao**.

> **Status: in progress.** The database, the analysis, the tool server and the agent workflow are built
> and tested, and so are the early warning list and the web app. The [120 test questions](evals/questions.py), the scorer and a text-to-SQL
> baseline are ready too. No language model has answered them yet, so no score is shown here.

## First finding: payment blocks matter less than they seem

Invoices with a payment block take **8.8 days longer** to clear. Compared with invoices from the same
vendor in the same month, the gap shrinks to **3.4 days, with a 95% interval from 0.7 to 6.8**. Most of
the simple gap comes from *which vendors* get blocked.

![Simple against like-for-like gap](docs/images/payment_block_gap.png)

This is the mistake the agent has to avoid. Read the whole [bottleneck report](docs/bottleneck_report.md)
and the [data report](docs/data_report.md).

## Second finding: machine learning did not clearly beat a simple rule

Every Monday, a list names 50 open invoices that may get stuck. On 19 closed weeks, "closest deadline
first" was right for **27.2 of 50**, and LightGBM for **32.5**. The gain of 5.4 has a 95% interval from
-0.8 to 10.8, so the product uses the simple rule, as [decided beforehand](docs/decisions/003-what-stuck-means.md).
The [model card](docs/model_card.md) shows where the model fails.

## The idea

A chatbot connected to a company database gives quick answers that can be wrong. Here the language
model never calculates and never types a number. It chooses a tested tool, and code fills in every
value from the tool's result.

## Rebuild the database

You need [uv](https://docs.astral.sh/uv/) and about 3 GB of free disk space.

```
git clone https://github.com/dhakshithamohanrao/p2p-process-agent
cd p2p-process-agent
uv run python -m pipeline.build
uv run python -m reports.make --models
uv run python -m early_warning.run
```

The first command downloads the log (729 MB, checked by MD5), converts it and compares the result with
the published totals. The second rebuilds both
reports and every chart. The third trains the early warning models. The university's server can be slow; a stopped download continues where it ended.

## The app

![A question, its answer and the evidence](docs/images/app.jpg)

```
uv run python serve.py
```

It has five pages: Ask, Process map, Early warning, Proposals and Quality. Without a language model, five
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
- 80 of the 120 questions stay locked until every choice is written down.
- The [text-to-SQL baseline](evals/text_to_sql.py) gets the same definitions, the same list of gaps and
  the same chance to repair a failed call.
- All questions were written by the project so far. Questions from other people are still to come.

## Data

[BPI Challenge 2019](https://data.4tu.nl/articles/dataset/BPI_Challenge_2019/12715853) by Boudewijn
van Dongen, CC BY 4.0: 1.6 million anonymized events from a Dutch paints and coatings company. The
data is downloaded, never stored in this repository.
What it cannot answer is written down in
[decision 001](docs/decisions/001-what-the-data-cannot-answer.md).

## Licence

AGPL-3.0, because the project uses pm4py, which is published under the same licence.
