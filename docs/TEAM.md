# How the team works

| Role | How many | Does | May write |
|---|---|---|---|
| Orchestrator | 1 | Plans, rules on disputes, reruns the tests itself, pushes | Docs |
| Coder | 1 | All product code and its tests | Code |
| Verifier | 1 per task | Checks against the plan, writes hidden checks | Hidden checks only |
| [Adversary](../.claude/agents/adversary.md) | A new one after every task, told nothing | Looks for whatever is wrong. No task counts as done before its report is answered | Nothing |
| Researcher | 1, always on | Real-world numbers with sources | `sources.md` |
| Scout | 1, always on | Things to reuse, and what makes scenes look real | `visuals_and_reuse.md` |

## Rules, and why

From Xavier's own research on running agents (December 2026):

1. **One writer.** Extra coders mostly add conflicts. Extra readers and a fresh-eyed checker do help ([Cognition](https://cognition.com/blog/multi-agents-working)).
2. **Checks the coder can't see or edit.** Agents pass visible tests and still fail hidden ones ([SpecBench](https://arxiv.org/abs/2605.21384)).
3. **"Done" is never taken on trust.** In one study an agent claimed progress in all 54 cycles; 56% had none ([Park and Choi](https://arxiv.org/abs/2607.25152)). The orchestrator reruns the tests.
4. **Short verdicts back to the coder:** what is wrong, not how the hidden check works. Detailed rejections may teach evasion ([Huang et al.](https://arxiv.org/abs/2609.28614)).
5. **Hard stop:** 3 repair rounds per task, or 2 without progress. Then the orchestrator decides in writing or asks Xavier.
6. **Every researched number is opened again by another agent** before it enters `ASSUMPTIONS.md`. Working links often don't support the claim they are attached to ([Onweller et al.](https://arxiv.org/abs/2605.06635)).
7. **Looks are judged by Xavier.** No test can decide whether it looks real.

## Look before building

Before a task is handed to the coder, someone searches the web for code, data, models or methods that already do that task. The result is a short note in `research_notes/Seattle robot simulator/prior_art.md`: what exists, its licence, whether we use it, copy the idea, or build our own, and why. The coder gets that note with the task. Nothing is reused without a licence that allows it, and the orchestrator opens the licence page before anything is copied.

## Helpers for the coder

Changed by Xavier on 2026-12-31: the coder may start helper agents to split a task into smaller parts that run at the same time. The coder remains the single owner of the code: it writes each helper's brief, gives it a list of files no other helper touches, integrates the result, runs the whole suite and reports. Helpers make no commits, start no agents, and follow the same rules as the coder. At most four at once. The checks after each task (orchestrator's rerun, verifier, a new adversary) are unchanged.
