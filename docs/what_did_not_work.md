# What did not work

**A 98% correct early warning.** The first definition of "stuck" was "longer than 60 days". It mostly found
vendors with long payment terms. Nothing was wrong with those invoices, so the definition was replaced.

**Machine learning on new weeks.** On the weeks used for choosing, LightGBM was right for 39 of 50 warnings
and clearly ahead. On 19 closed weeks it was right for 32.5, against 27.2 for a simple rule, and the interval
of the gain includes zero. The product uses the rule. See the [model card](model_card.md).

**Almost perfect warnings that helped nobody.** An early version was right for 49.8 of 50. It warned one or
two days before the deadline, too late to act. Every warning now comes at least seven days ahead.

**Probabilities.** The model's score is not a probability. Where it says 94%, about 72% got stuck. This was
visible before the final test and is not solved, so the app says so.

**Results that changed between two runs.** The database returned equal values in a changing order. The final
test gave 32.1 and then 32.7. Every choice between equal values is now fixed, and two runs give the same file.

**The popular fix.** A second payment run sounds like the obvious answer to "75% are cleared on a Thursday".
The [simulation](what_if.md) says it saves less than two days of about 45.

**The first free model.** Loading it on the graphics card crashed, because Windows also reserved ordinary memory
for it. On the processor it works. The agent then got only 20 of 40 questions right and answered four
wrongly with full confidence, for example the number for all items when the question was about one group. The
[fixes](local_model.md) are in code, not only in the prompt.

**A full drive.** The model server kept old prompts in memory, up to 8 GB, and we first wrote that it needs 2 GB.
That is now switched off, and it stays at about 3 GB. When memory runs short, Windows enlarges its page file on drive C:, and the drive was nearly full.
The model now refuses to start if less than 5 GB of memory is free.

**A test that never asked.** Once, two questions ran before the model had started, and the runner stored them as wrong
answers. Those two rows were thrown away. A lost connection now stops the run and stores nothing.

**A check that blocked its own sentence.** Code adds a note about recent orders. The note contained a year, and
the check against invented numbers rejected the whole answer because of it.

**A container that did not start.** The app loaded the simulation library, which the container does not have.
All tests on the development computer passed. Only the check that starts the container found it.

**A practice score that was too good.** The agent got 82% of the practice questions right and 58% of the new ones. A
rule that helped in practice, "lateness needs an assumed payment term", made the small model refuse plain questions
about waiting times.

## Not done yet

- The agent refuses too often. In the [fair test](fair_test.md) that was its most common mistake.
- Every question was written by the project. Questions from other people are missing.
- The app runs in a container but is not online. Its Azure files are checked, but never used.
- The comparison with a private model on an own server is missing.
