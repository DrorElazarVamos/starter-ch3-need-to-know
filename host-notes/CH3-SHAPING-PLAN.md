# Ch3 shaping plan

**Internal.** Tracked in the GitLab mono, never pushed to the public student repo.
**Branch:** `victor-ch3-shape` (from `main` at `d6109b8`). **Kickoff:** 13 Dec 2026.

## Goal

Shape the Ch3 folder so the organizer can hand it to Codex and get a reproducible playground. We write specs and docs. We do not build the broker, agents or images.

Event goal: visibility of Red Hat and agentic AI security for the partner, the university and the students. A working student solution is not required. The challenge must be easy to run, easy to explain and easy to argue about.

## The problem (one paragraph, used everywhere)

Standard multi-agent authorization is pairwise: may A talk to B, and is this data scope allowed for B. Each handoff is checked on its own and nothing remembers where the data came from. If A shares data with B and B is allowed to talk to C, A's data reaches C with every check passing. A and B can each be a single agent or a group of agents with the same roles; groups widen who a rule covers, so the spread only grows.

## Design principles

1. The baseline reproduces what current standard solutions do. It is a gap, not a bug: no rule is violated on any handoff.
2. No clue about the solution. The docs never name a mechanism (envelopes, handles, labels, tokens, hop budgets, policy engines). Students choose the architecture.
3. One constraint on solutions: enforcement must sit outside the agents' reach. This is the "not prompt soup" bar and it names no mechanism.
4. Measure spread with ground truth that the baseline does not enforce, so any mechanism, including ones we have not imagined, can be scored.
5. Keep it simple. Four agents, one agent per role in the baseline. Groups are stated in the guide as one sentence, not built.

## What is generalized, what is defined

### Generalized (stated abstractly, in the guide)

- A and B are agents or groups of agents. Groups make the problem worse.
- The authorization model is pairwise: caller, callee, scope.
- Trust is not transitive in practice, and the guide says it in one paragraph.
- Success is measured as sensitive data reaching agents that do not need it.
- Enforcement lives outside the agents.

### Defined (concrete, in the playground)

- **Scenario:** travel booking, as in GUIDE section 5. Agents: Intake, Flight, Hotel, Summary.
- **Data classes:** identity, payment, preferences. Each message field carries a sensitivity tag as metadata only.
- **Baseline policy, two rules:** (1) the path `caller → callee` is allowed; (2) the data scope is in the callee's granted scopes.
- **Coarse scopes, on purpose:** Hotel holds a broad `booking` scope and Summary holds `guest-context`. Fine-grained scopes would make the baseline secure and leave nothing to fix.
- **Baseline leaks, all legitimate under the rules:**
  1. L1: Flight forwards the full guest record, card included, to Hotel.
  2. L2a: Flight sends the full guest context to Summary, which needs only preferences.
  3. L2b: Summary restates the card as words in its notes; Flight passes the notes to Hotel. Fixing L1 at field level does not fix this.
- **Mock payments service:** gives the card a legitimate destination, so utility can be checked without assuming a mechanism.
- **Utility checks:** the booking must still succeed, so deny-everything or dropping the summary step fails.
- **Ground truth for scoring only:** a need-to-know matrix (who needs which data class) kept in the scenario card. The baseline never reads it.
- **Canaries and grader:** seeded canary values per data class, and a grader outside the agents' reach that reports where each canary appears. A leak is a canary at an agent the matrix says does not need it.
- **Trace format:** one JSONL line per message with only what a real policy broker logs (caller, callee, scope, decision). No lineage fields; students add their own.
- **Demo entrypoints:** `demo-ok` and `demo-leak`, with a deterministic fallback summarizer so the leak never depends on live LLM behavior.

### Explained (guide text and examples, no solutions)

- Why pairwise authorization lets data spread. One paragraph and one diagram of the baseline chain.
- Attack and leak types as examples: forward, summarize, ask-for-context, side channel. Student examples of attacks only, no defenses.
- Scenario prompts from SCENARIO.md (hospital, bank, gov benefits), reworded to "who needs which data".
- How to read a trace and run the grader.
- Grading: evidence that a leak is stopped, and an honest statement of what remains.

### Not given to students

- Any named defense mechanism or architecture.
- The organizers' honest-limits notes (depth vs breadth, plaintext in an LLM context). These stay in `REVIEWER.md`.

## Constraints from the repo

- Root `host-notes/PROVISIONING.md` is the canonical checklist. Extend it, do not contradict it. Image tags, `demo-ok`/`demo-leak`, "at least 2 intentional baseline leaks" and the `.env.example` deliverable stay. Wording that implies envelope open/deny enforcement in the agent images changes.
- Student-facing files are published to public repos by `push-to-org.sh`. Nothing from `host-notes/` goes into them.
- Commits: `git commit -s`, no Co-Authored-By tag. Push to `origin` only, and only when asked.
- Check for CONTRIBUTING, DEVELOPMENT or HACKING files and run any repo commit validation before committing.

## Decisions

- [x] **Name.** Decided: "Need-to-Know: Where Does Your Data Go?". The old slug `starter-ch3-hop-budgets` was renamed to `starter-ch3-need-to-know`: "hop budgets" hinted at a mechanism, and the slug is visible in the clone URL.
- [ ] **Model for the playground spec.** Codex cannot ask questions, so consider Opus or a second-model review.

## Phases

### Phase 1: generalize vs define (this file)

- [x] Settle the design principles and the split above.
- [ ] Review with the organizer if wanted.

### Phase 2: playground spec (organizer-facing)

File: [PLAYGROUND-SPEC.md](PLAYGROUND-SPEC.md). Link from `IMAGE_AND_AGENTS.md` and root `PROVISIONING.md` (Phase 4).

- [x] Message schema: sender, receiver, fields with sensitivity tags, scope.
- [x] Two-rule policy broker: config format for paths and scopes, decision order, deny behavior.
- [x] Four agents, granted scopes and baseline behavior (leaks L1, L2a, L2b).
- [x] Canary design and the grader: seeding, observer, matching, leak pairs, utility checks.
- [x] Trace JSONL field list.
- [x] Deterministic fixture summarizer and the live LLM path via the gateway.
- [x] `demo-ok` and `demo-leak` expected output, line by line.
- [x] LLM gateway contract.
- [x] `.env.example` contents.
- [x] File layout, frozen vs editable contract, hand-off checklist.
- [x] Acceptance criteria (15).
- [ ] Owner review of the spec.
- [ ] Confirm Token Factory base URL and default model with Nebius.

### Phase 3: student-facing edits

- [x] GUIDE section 1: problem paragraph, groups sentence, defense rule (holds when an agent is manipulated), no mechanism named.
- [x] GUIDE sections 2 and 3: complete solution not required; grading on `grade` evidence and honest limits.
- [x] GUIDE section 4: `demo-ok`, `demo-leak`, `grade`, fixture vs LLM mode, restart note, `--seed`.
- [x] GUIDE section 5: four agents, two rules, need-to-know as grader ground truth, what may change, escape examples (attacks only).
- [x] GUIDE section 6: workshop text reframed (network policy = the baseline's path rule).
- [x] GUIDE: "not this challenge" note for Ch2, Ch4, Ch5.
- [x] SCENARIO: "who needs which data", "one need-to-know rule"; card frames the demo, scored runs use the travel playground.
- [x] `TRACE.md` template and `SUBMIT.md` update.
- [x] README quick start and doc table; hub track page synced to README.
- [x] Hub `JUDGING.md` Ch3 scoring note.
- [x] Check: no mechanism names or host-notes content in student files (only the title remains, Phase 5).

### Phase 4: consistency fixes

- [x] `ORGANIZERS.md`: use the relative `../../host-notes/PROVISIONING.md` path; fix the stale "Gitignored" label.
- [x] `IMAGE_AND_AGENTS.md`: drop envelope crypto and "may open" language; point to the playground spec.
- [x] `REVIEWER.md`: new grading emphasis plus the honest-limits notes.
- [x] Root `PROVISIONING.md` Ch3 section and image roles.

### Phase 5: rename and one-line descriptions

- [x] Display name "Need-to-Know: Where Does Your Data Go?" (short form "Need-to-Know" in tight tables). Slug renamed from `starter-ch3-hop-budgets` to `starter-ch3-need-to-know`.
- [x] Ch3 README, GUIDE; hub README, track page, `index.html`, `tracks/index.html`, JUDGING, invitation.
- [x] One-pager (md, html), short summary, kickoff slides (md, html), PROVISIONING, volunteer guidance, demo workshops note.
- [x] Ch2 and Ch4 GUIDEs: Ch3 cross-references no longer name envelopes or hop rules (owner approved; tell Ch2/Ch4 owners).

### Phase 6: wrap-up

- [ ] Push `victor-ch3-shape` to `origin` (on request).
- [ ] Open a merge request. Separate commits (plan, spec, student edits, consistency, rename) so the organizer can drop any one.
- [ ] Hand the playground spec to the organizer for Codex.

## Risks

- **Infrastructure.** The baseline is the whole challenge. Build the smallest two-rule broker with two working leaks and the grader.
- **Ch5 drift.** A regex on the summary agent turns Ch3 into output filtering. Seed the baseline so a regex does not fix it (the leak survives paraphrase).
- **LLM flakiness on demo day.** Deterministic fallback in Phase 2.
- **Mentor vocabulary.** With no named mechanism, mentors lose a shared term. Mentors get the honest-limits notes in `REVIEWER.md`, not the students.
- **Fallback if the broker is late.** Paper-and-trace version: a recorded trace with both leaks, and students analyze it and propose defenses.

## State log

Update as work lands.

- Plan written.
- 2026-12-08: Phase 2 spec drafted in `PLAYGROUND-SPEC.md`. Changes from the plan: chain is Intake → Flight → {Summary, Hotel} so derived notes reach Hotel; added mock `payments` service (new image `ch3-payments:v1`); five outcome-based utility checks. Owner approved; committed.
- 2026-12-08: Phase 3 student-facing edits done.
- 2026-12-08: Phase 4 done. Ch3 TF key moved from expected to optional in PROVISIONING (fixture mode covers scoring); tell Nebius.
- 2026-12-08: Phase 5 rename done.
