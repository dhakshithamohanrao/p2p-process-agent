# p2p-process-agent

An AI agent that explains why a purchasing process is slow, proves its answer with data, and asks a
person before it acts. Built by **Dhakshitha Mohan Rao**.

> **Status: in progress.** Phase 1 (trustworthy data) is being built. Results appear here only after
> they are measured.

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
```

The command downloads the log (729 MB, checked by MD5), converts it and compares the result with the
published totals. The university's server can be slow; a stopped download continues where it ended.

## Data

[BPI Challenge 2019](https://data.4tu.nl/articles/dataset/BPI_Challenge_2019/12715853) by Boudewijn
van Dongen, CC BY 4.0: 1.6 million anonymized events from a Dutch paints and coatings company. The
data is downloaded, never stored in this repository.
What it cannot answer is written down in
[decision 001](docs/decisions/001-what-the-data-cannot-answer.md).

## Licence

AGPL-3.0, because the project uses pm4py, which is published under the same licence.
