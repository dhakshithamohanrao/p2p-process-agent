# 002: Choices before the closed set

**Status:** accepted on 25 December 2026, before any closed question was run

The 80 closed questions are opened once. Everything below is fixed first, so that the result cannot steer it.

| Choice | Fixed as |
|---|---|
| Code | The commit that adds this file. Prompts, tools, checks and scoring do not change before all runs are done. |
| Model | Qwen 3.5 with 4 billion parameters, text part, 4-bit file, on the processor. Temperature 0, seed 1, no thinking. |
| Systems | Full agent, tools without the two checks, and text-to-SQL. All use the same model. |
| Repeats | Three per system. Settings are fixed, but result IDs are random and can change an answer. |
| Main result | Share of right answers over all 80 questions, for each system. |
| Main comparison | Full agent minus text-to-SQL, paired on the same questions. |
| Second comparison | Full agent minus tools without the checks, paired in the same way. It shows what the checks add. |
| Uncertainty | 95% interval from 10,000 draws of whole questions, never of single repeats. |
| Also reported | Right answers by type and language, wrong answers that sound right, correct refusals, wrong refusals, seconds per question, groups of errors. |

## Rules

- A crash or an answer that fails the checks counts as wrong. If the computer cannot reach the model, the question was
  never asked: the run stops and asks it later.
- A plain "The data cannot answer this question" at the start counts as a refusal, also if the model forgot to mark it.
- An interrupted run continues where it stopped. No answer is repeated because it was wrong.
- The result is published, whoever wins. If the agent is changed afterwards, these 80 questions are no longer a fair test.

## What we already know is weak

- The project wrote all questions itself. Questions from two other people are still missing. They will be scored as a
  separate set.
- The agent was improved on the 40 development questions, the text-to-SQL version was not.
- The scoring checks numbers, refusals and named assumptions. It does not judge whether every sentence is good.
- Only one small model is tested, because the project has no budget for a paid one.
