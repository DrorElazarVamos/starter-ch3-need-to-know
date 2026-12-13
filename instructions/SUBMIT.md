# Submit — Challenge#3

Full process: [hub submission guide](https://github.com/agentic-ai-security-biu-2026/hackathon-hub/blob/main/docs/submission.md).

## Repo

- [ ] Published under [`agentic-ai-security-biu-2026`](https://github.com/agentic-ai-security-biu-2026) as **`ch3-<team-slug>`**
- [ ] Was private during build is fine; **public** by **22 Dec 2026, 23:59**
- [ ] Tag **`submission-v1`** on the default branch
- [ ] Apache-2.0 `LICENSE`; no real PII/secrets (`.env` stays local)

## README

- [ ] Team name + member names (and GitHub usernames)
- [ ] Challenge#3 — Need-to-Know: Where Does Your Data Go?
- [ ] **Demo link** (slides **or** ≤5–7 min recording) — reachable without asking you
- [ ] How to run / pointer to `GUIDE.md`

## Challenge artifacts

- [ ] `scenarios/SCENARIO_<name>.md` completed (template: `scenarios/SCENARIO.md`)
- [ ] `TRACE.md`: baseline, ≥2 attacks/failures, ≥2 defenses with before/after `grade` output
- [ ] Every command in `TRACE.md` reproduces on a fresh clone
- [ ] Nothing under `harness/`, `scenarios/trip-basic.json`, or `config/need-to-know.toml` claimed as a defense (or explained)
- [ ] Demo: one leak → one defense that stops it → one residual
