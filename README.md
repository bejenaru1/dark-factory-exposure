# Dark Factory: Exposure

Entry for the Starfield / BAND Dark Factory Hackathon 2026.

**Team:** Alexandru-Eduard Bejenaru (solo)
**Track:** Exposure
**Stage reached:** 1. `stage-1/` passed an independent review and the isolated harness. Stage 2 was started but not finished.

Three Codex seats in one BAND room (Lead, Builder and Reviewer) planned, built, reviewed and froze the Exposure stage-1 service. The only human input was one dispatch message and one infrastructure notice after a provider usage limit. Both are disclosed in `FACTORY.md`.

**Video:** https://youtu.be/x8Jgq5dFZC4 (real footage of the BAND room, 3 min)
**Presentation:** `presentation.pdf`

## How to read this repository

| Path | What it is |
|---|---|
| `FACTORY.md` | How to set up the factory: seats, design choices and their cost, time and spend, how it caught bad work, and the human input |
| `mandates/` | One generic mandate per seat: `lead.md`, `builder.md` and `reviewer.md`. Each names its harness and model. |
| `room.json` | The full BAND room session, downloaded unchanged |
| `usage.json` | Tokens per model for the three seat sessions (`python -m harness usage`) |
| `stage-1/` | The complete stage-1 service: `Dockerfile`, `RUN.md`, source, tests and `NOTES.md` (spec checklist and measurements) |
| `stage-2/` | Unfinished. The frozen stage 1, copied and partly widened before the factory stopped. It does not claim stage 2. |

The seats wrote all the code under `stage-N/` in the BAND room. The git history is unchanged; the commits after the seats' work add only this README, `FACTORY.md`, `mandates/`, `usage.json` and `room.json`.

## Run and check stage 1

To build and run the service, follow `stage-1/RUN.md`. To check it, run this from a checkout of the challenge repository:

```sh
python -m harness run --track exposure --repo <this repo> --stage 1 --mode isolated --out <new dir>
```
