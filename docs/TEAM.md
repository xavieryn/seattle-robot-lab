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
