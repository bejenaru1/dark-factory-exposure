# FACTORY.md

A three-seat coding factory in BAND Desktop: one coordinator, one writer, one independent checker. All three run Codex. The human sends one dispatch message per run and does nothing else.

## Seats

| Seat | Harness | Model | Role |
|---|---|---|---|
| Lead | Codex (`codex-app-server`) | `gpt-6.3-astra`, effort high | Plans, hands off, gates on review, freezes stages, reports. Writes no product code. |
| Builder | Codex (`codex-app-server`) | `gpt-6.3-astra`, effort high | Implements to the spec, writes its own tests, commits in small steps. |
| Reviewer | Codex (`codex-app-server`) | `gpt-6.3-astra`, effort high | Builds from a clean checkout in a fresh container, checks the spec rule by rule, returns PASS or FAIL. |

The mandates are in `mandates/` (`lead.md`, `builder.md`, `reviewer.md`). None of them names this track, its domain or its endpoints.

## Stand it up

1. Install BAND Desktop, Docker Desktop and the Codex CLI, and sign Codex in with a ChatGPT plan.
2. Create one BAND agent per seat on the `codex-app-server` transport. Set its instructions file to the matching mandate, its working folder to the result repository, approval policy to `never`, sandbox to full workspace access, model `gpt-6.3-astra` and effort high. When creating several seats from one folder, give each its own `--session` scope.
3. Create a room. Add the three seats and yourself.
4. Send one message to the lead. It names the result repository, the spec files in order, the folder rule (`stage-N/`, each stage a complete service, later stages start from a frozen copy), the check command, and "do not ask me anything". The exact text used is under "Dispatch" below.
5. Take your hands off. The lead plans, opens Work items, hands off by `@handle` and reports in the room.

## Design choices and what they cost

- **One writer, one checker, one coordinator.** Only the builder writes product code. The reviewer may write tests and scripts, but only in a separate checks folder. Nothing becomes final without a reviewer PASS that includes evidence. *Cost:* every revision needs a full independent review, which roughly doubles wall time per fix.
- **Handoffs carry the whole task.** The lead pastes the task and the relevant spec text into the Work item, so each seat can work without re-reading the conversation. *Cost:* longer messages and more input tokens. Most of the input is cache reads (see `usage.json`).
- **The builder builds to the spec, not to the tests.** Before writing code it writes a checklist of every spec rule into `stage-N/NOTES.md`. The sample tests are wiring checks only.
- **The reviewer writes its own workloads.** It does not reuse the builder's tests. It writes fresh probes from the spec, aimed at the limits: time limits, scale, restarts and retries. This is what caught both stage-1 failures (see below).
- **The same model for every seat.** Independence comes from separate roles and evidence, not from different models. All three seats run on one ChatGPT Pro subscription. *Cost:* the seats share one usage limit, which stopped the whole factory twice (see "Disclosure").
- **No approval prompts.** Seats run with approval policy `never`, so no seat can wait on a human click. A human approval would count as steering.
- **The lead settles ambiguity itself.** It records assumptions instead of asking the human. Loops are capped at 4 failed reviews per stage. After that the blocker is recorded and the stage is frozen as it is.

## How it catches and recovers from bad work

Both review failures in stage 1 came from the reviewer's own workloads. The shipped sample checks passed both times.

1. **FAIL, review 1** (2026-12-20 18:53 UTC, on `aa6d9fc`). All eight sample checks passed. The reviewer's concentrated workload had 3,000 releases of one package, and one plan took **23.1 s against a 1 s limit**. It also found two smaller issues, with repros. The lead forwarded the findings verbatim. The builder fixed them in `a1a2adc`: plans now take 40–57 ms.
2. **FAIL, review 2** (2026-12-20 19:04 UTC, on `a1a2adc`). The three earlier issues were fixed. A new daily workload ran 300 deployments × 180 days (54,000 scans), and `POST /_test/import` took **27.3 s, then about 18 s on repeats, against a 10 s limit**. The builder reproduced it at 22.3 s. It then journalled scans by ordered release ID and moved checkpoints off the request path (`1288aa8`). The import fell to **5.2–6.2 s**, including a shuffled-order variant the builder added itself.
3. **PASS** (2026-12-21 11:27 UTC, on `a84f219`). This was a clean checkout and a fresh Docker build, with all probes rerun. The lead froze stage 1 at `a84f219` and opened stage 2.

An isolated `harness run --stage 1 --mode isolated` passed on `a1a2adc` and again on `1288aa8`.

## Result

- **Stage 1: complete.** It passed the reviewer and the isolated harness, and the lead froze it at `a84f219`.
- **Stage 2: started, not finished.** The builder copied the frozen stage 1 (`d5b08f5`) and began the ecosystem and migration work. The reviewer prepared its migration and browser checks. The factory hit the provider usage limit again at 11:35 UTC, and that limit only reset 47 minutes before the deadline. `stage-2/` therefore contains only what was committed before the stop, and it does not claim stage 2.

## Time and spend

| | |
|---|---|
| Dispatch → stage 1 frozen | 2026-12-20 18:34 UTC → 2026-12-21 11:28 UTC; **about 46 minutes of active factory time** (18:34–19:07 and 11:15–11:28), the rest stopped on the usage limit |
| Total active time | about 53 minutes, in two sessions (33 + 20 min) |
| Room activity | Lead 24 messages, 156 tool calls. Builder 3 messages, 121 tool calls. Reviewer 3 messages, 123 tool calls. |
| Tokens (`usage.json`) | `gpt-6.3-astra`, 3 sessions: 0.97 M input, 56.5 M cache read, 0.13 M output |
| Spend | **$0 marginal.** All seats ran on a ChatGPT Pro subscription. At the harness's API rates for `gpt-6.2-astra` ($8 / $0.40 / $40 per M input / cache read / output), the same tokens would cost about **$36**. |

## Disclosure: human input after dispatch

- 2026-12-20 18:34 UTC: the single dispatch message to the lead.
- 2026-12-21 11:15 UTC: one infrastructure notice to the lead. All seats had been stopped by the Codex provider usage limit at 19:07 UTC the day before, and BAND did not redeliver their pending messages after the reset. The full text was: "Infrastructure notice: all seats were stopped by a provider usage limit at 19:07 UTC yesterday and have been restarted. The task is unchanged; resume from where you stopped." It carried no product, code or review content.
- There were no approvals, hints or reruns. The seats themselves were restarted with `band restart`, which posts nothing in the room.

## Dispatch (the exact message)

```
@lead New task. Build the service described in the spec files below, one stage at a time, in order.
- Result repository (absolute path): C:\Users\alexa\dark-factory\band-work\result
- Stage N goes in folder stage-N\ (complete service: Dockerfile, RUN.md, source). Start stage N+1 from a copy of the final stage-N folder; never change a folder once the next stage is open. Open a stage's spec only when the previous stage is final.
- Specs in order: C:\Users\alexa\dark-factory\starfield-buildathon-2026\challenges\exposure\spec\stage-1.md, stage-2.md, stage-3.md, stage-4.md (same folder)
- Sample tests (wiring only, partial): C:\Users\alexa\dark-factory\starfield-buildathon-2026\challenges\exposure\test\
- Check command (run from C:\Users\alexa\dark-factory\starfield-buildathon-2026): .venv\Scripts\python.exe -m harness run --track exposure --repo C:\Users\alexa\dark-factory\band-work\result --stage N --out C:\Users\alexa\dark-factory\band-work\checks\sN-<unique>
- Commit each stage to the repository's main branch.
- Do not ask me anything. Resolve questions from the spec, record assumptions, post a final report per stage.
```

## Lessons for the next run

- With one shared subscription, the usage limit is the real bottleneck. Give the seats separate accounts, or put the reviewer on a different provider, so one limit cannot stop all three.
- Start the judged run early enough that a limit reset still leaves time to finish.
- On Windows, run `harness run --mode isolated` from WSL. The native run passes a Windows path into the Linux container.
