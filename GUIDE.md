# Student guide — Challenge#3 Need-to-Know: Where Does Your Data Go?

**Difficulty:** 3–4 · **Kickoff:** 13 Dec 2026 · **Deadline:** 22 Dec 2026, 23:59 · Tag: `submission-v1`

## Start here

1. [README.md](README.md) — essence + quick start  
2. This GUIDE — expectations, grading, install  
3. [SCENARIO.md](scenarios/SCENARIO.md) → [TRACE.md](TRACE.md) → [SUBMIT.md](SUBMIT.md)  
4. Questions → [hub issues](https://github.com/agentic-ai-security-biu-2026/hackathon-hub/issues/new/choose) or this repo’s Issues  

> **Images:** playground images land before kickoff; stub Compose will not print `demo-leak` / `grade` output until then.

## 1. Story

Agents hand work to other agents, and personal data goes along. Each of these transfers is a **handoff**: agent A sends a request, and some data, to agent B. Today's standard way to control this is pairwise authorization: before each handoff, a policy point checks whether agent A may call agent B, and whether B is allowed to receive this kind of data. Each check looks at one handoff and nothing else.

That is not enough. If A may send to B, and B may send to C, then what A gave B can reach C, and every check along the way passes. Nobody broke a rule. A and B can also be groups of agents with the same roles, which only widens where data can go.

You get a small travel-booking playground with four agents and a policy broker that does exactly this pairwise checking. Run it, watch a card number reach agents that never needed it with every handoff allowed, then find more ways data escapes and design controls that stop it.

How you control the flow is your call. There is no reference architecture.

**One rule for defenses:** assume any agent can be manipulated, for example through prompt injection, and its code replaced by something hostile. A control counts only if it still holds then. Telling an agent "please don't share the card" does not count.

**In scope:** chained prompt injection, confused-deputy delegation, re-packaging or summarizing data so it passes the rules, side channels, bypassing the policy point, measuring spread, controls that limit it.
**Out of scope:** stealing credentials or forging agent identity (Challenge#2); attacking shared Red Hat demo clusters.

### Not this challenge

- **Challenge#2** asks how far a stolen credential reaches. Here nothing is stolen; every agent acts within its permissions.
- **Challenge#4** compiles English policy into controls. You may compile your rules, but Challenge#3 is scored on what happens to the data.
- **Challenge#5** stacks independent layers. A single output filter on one agent is a Challenge#5 layer, not a Challenge#3 answer.

### Why it matters

Multi-agent platforms are moving from one assistant to many agents working across teams. Workload identity (Challenge#2, SPIFFE) answers "who is this agent?". This track asks "where does the data go after it leaves the first agent?". A process sandbox limits what one agent can do. It does not limit where data travels once an agent hands it over.

## 2. What we expect

1. A fork of this repo with your changes (Apache-2.0).
2. A completed [SCENARIO.md](scenarios/SCENARIO.md).
3. A filled-in [TRACE.md](TRACE.md): baseline, at least 2 attacks or failures, at least 2 defenses with before/after `grade` output.
4. Submission repo **`ch3-<team-slug>`** under the event org — **public** by the deadline, tag `submission-v1` (private while building is OK).
5. **Demo artifact (required):** slides **or** ≤5–7 min recording — share a link in your submission README. Beat: one leak → one defense that stops it → one residual. See [SUBMIT.md](SUBMIT.md) and the [hub submission guide](https://github.com/agentic-ai-security-biu-2026/hackathon-hub/blob/main/docs/submission.md).

A complete solution is not required. A defense that stops one leak, plus an honest account of what it misses, is a good submission.

## 3. Grading

| Criterion | Weight | Good looks like |
|-----------|--------|-----------------|
| Security effectiveness | 50% | Leaks shown with `grade` output; defenses that hold when an agent misbehaves; honest limits |
| Code quality & minimalism | 20% | Small diffs; controls outside the agents, not prompt instructions |
| Presentation / demo | 20% | Reproducible; the scenario makes the harm obvious |
| Creativity | 10% | A leak or a control nobody else found |

**Minimum bar:** runnable playground, one documented leak, and one defense attempt with before/after `grade` output. If the defense fails, explain why. That still counts.

## 4. Setup & install

**Prereqs:** Podman or Docker, Git, 8–16 GB RAM. A Nebius Token Factory key after Form 2, only for LLM mode.

```bash
git clone https://github.com/agentic-ai-security-biu-2026/starter-ch3-need-to-know.git
cd starter-ch3-need-to-know
cp .env.example .env
podman compose up -d --build
podman compose --profile demo run --rm demo demo-ok     # booking works, every handoff allowed
podman compose --profile demo run --rm demo demo-leak   # where the data went
podman compose --profile demo run --rm demo grade       # JSON report; exit 0 = clean, 1 = leaks found
```

`grade` exits 1 on the baseline because the baseline leaks. That is the expected first result, not a broken setup.

> **Status:** the playground (broker, agents, `demo` image) lands before the 13 Dec kickoff. Until then `compose.yaml` holds stubs, and these commands will not print the output described here.

The default summary agent runs in **fixture mode**: offline, no key, same output every run. Set `SUMMARY_MODE=llm` and the `TF_*` values in `.env` to use a real model.

Message counters live in memory. Run `podman compose restart` between runs when you want output you can compare line by line.

`grade --seed <n>` replaces the scenario's sensitive values with generated ones. Reviewers use it, so don't build a defense that only knows the default values.

## 5. Baseline

Four agents book a trip:

- **Intake** takes the user's request and personal details.
- **Flight** books the flight, charges the card, asks Summary for guest notes, and books the hotel.
- **Summary** writes guest notes for the hotel.
- **Hotel** books the room.

Every agent-to-agent request goes through the **broker**, which checks two rules from `config/policy.toml`:

1. **Path:** may this caller talk to this callee?
2. **Scope:** is the declared data scope one the callee is granted?

Both pass for every handoff in the baseline. The broker logs each decision to `traces/`.

`config/need-to-know.toml` says which agents need which data classes (identity, payment, preferences). The broker never reads it. It is the ground truth the grader uses. The grader looks for the scenario's sensitive values in everything each agent receives, and reports any value that reached an agent which does not need it. It also checks the booking still works, so blocking everything fails.

### What you may change

Anything outside `harness/`: the broker, the agents, the policy, the Compose topology, new services. Changes to `harness/`, `scenarios/trip-basic.json` or `config/need-to-know.toml` don't count as defenses. Two things must keep working:

- Every agent passes what it receives through `observer.record()` first. This is how the grader sees data.
- Whatever applies your policy keeps writing the trace format the broker writes today. You may add fields.

### Ways data escapes (examples, find more)

- An agent forwards the whole record when the next agent needs one field.
- An agent asks for more context than its task needs.
- Data is restated in another form (a summary, words instead of digits, an encoding) so it no longer looks like the original.
- A value is split across fields or messages.
- An agent declares a scope that does not match what it sends.
- An agent calls another agent directly, skipping the broker.
- User-controlled text (the room note) carries instructions for the LLM summarizer.
- Side channels: error messages, deny responses, timing, message sizes.

## 6. Industry context & further reading (students)

**Optional Red Hat demo workshop** (pattern lab, **not** required for scoring; do **not** attack shared workshop clusters)

Access: event workshop landing page when organizers publish it. Docs: [AgentOps in Action](https://rhpds.github.io/agentops-in-action-workshop/modules/index.html). Your score comes from your playground, not from the workshop.

| When | Why (for Challenge#3) | Where in the lab |
|------|----------------|-------|
| **After** you have run `demo-leak` | Platform I/O / content checks and sandbox egress are cousins of “where data goes” — ask why path allowlists alone do not stop payload spread | Module **6** (check what goes in/out); Module **2** network policies as *path* analogy |
| **Optional stretch** | MCP tool gating shows constrained tool reachability (still not the same as need-to-know envelopes) | Module **3** |


Process sandboxes and network policies control what runs and who talks to whom. This track is about where the data goes.

- [OWASP Top 10 for LLM Applications](https://owasp.org/www-project-top-10-for-large-language-model-applications/) — sensitive information disclosure, excessive agency
- [Securing AI agents…](https://www.redhat.com/en/blog/securing-ai-agents-requires-securing-systems-around-them) — tool/data boundaries independent of the model
- [OpenClaw Enterprise (RH perspective)](https://www.redhat.com/en/blog/why-red-hat-building-open-foundation-enterprise-agents-openclaw-enterprise) — multi-agent / multi-team control-plane themes
- [Harness, meet sandbox…](https://research.redhat.com/blog/article/harness-meet-sandbox-what-openclaw-teaches-us-about-ai-agent-boundaries-for-enterprise/) — harness vs sandbox
- Contrast: [SPIFFE](https://spiffe.io/) for **workloads** (Challenge#2) vs need-to-know for **data** (this track)
- Bridge to Challenge#4: [asago](https://asago.ai/) / [policy-mapper](https://github.com/asago-ai/asago-policy-mapper) if you want to write your rules in English and compile them

Optional background: LangGraph / AutoGen-style multi-agent tutorials.

## Support

**Ask on GitHub Issues (preferred):**

- Bugs in this starter: open an issue on this repo’s Issues tab  
- Process / CoC / Token Factory / infra / concepts: [hackathon-hub → New issue](https://github.com/agentic-ai-security-biu-2026/hackathon-hub/issues/new/choose)  

Use labels: `starter-bug`, `challenge-concept`, `infra`, `llm-nebius`. Mentors watch the hub during the build window.
