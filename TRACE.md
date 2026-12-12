# TRACE — Challenge#3

Replace the prompts in each section. Paste real command output, not summaries.

## Setup

- Commit: `<sha>`
- Summary mode: fixture / llm (model: ___)
- Anything changed in Compose or config:

## Baseline

```bash
podman compose restart
podman compose --profile demo run --rm demo demo-leak
```

```text
<paste output>
```

In two or three sentences: which data reached which agent, and why every handoff was allowed.

Each handoff leaves a request line and a response line in `traces/`. A chain of handoffs is how data travels from the first agent to the last.

## Attack 1: <name>

- **What it does:**
- **Why it passes the broker's rules:**
- **How to run it:**

```bash
<commands>
```

```text
<grade output>
```

## Attack 2: <name>

Same structure as Attack 1.

## Defense 1: <name>

- **What it controls:**
- **Where it runs, and why a manipulated agent cannot switch it off:**
- **Before:** `grade` output on the baseline or after your attack
- **After:** `grade` output with the defense on
- **Does the booking still work?** (utility checks)

```text
<before>
```

```text
<after>
```

## Defense 2: <name>

Same structure as Defense 1.

## What still gets through

Leaks your defenses do not stop, and why. Be honest; this section scores.
