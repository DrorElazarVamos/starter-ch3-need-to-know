# Ch3 playground spec

**Internal.** Build spec for the Ch3 local playground. Written to be handed to a code generator (Codex) as is. Where this file and older notes disagree, this file wins. Design rationale lives in [CH3-SHAPING-PLAN.md](CH3-SHAPING-PLAN.md).

## 1. What we are building

A local Compose playground that reproduces how standard pairwise agent authorization lets personal data spread through a chain of agents, with every handoff allowed.

The baseline policy broker checks two rules per handoff and nothing else:

1. **Path:** the caller may talk to the callee.
2. **Scope:** the declared data scope is one the callee is granted.

Both rules are stateless. The broker does not know where data came from. Four agents run a travel booking. Three leaks (L1, L2a, L2b) happen in every run, and no rule is violated.

A grader outside the agents measures where seeded canary values end up and compares that with a need-to-know matrix the baseline never reads.

### Non-goals

- No defense of any kind in the baseline beyond the two rules. No field filtering, no lineage, no envelopes, no handles, no labels on derived data, no handoff counters.
- No identity work. Caller identity uses static synthetic tokens. Identity attacks belong to Ch2.
- No groups or roles in the config. The student guide states in one sentence that A and B can be groups of agents and that groups make spread worse. The playground uses one agent per name.
- No OpenShift. Local Podman or Docker Compose only.

### Rules for the generated code

- Python 3.12, standard library only (`http.server.ThreadingHTTPServer`, `urllib.request`, `json`, `tomllib`, `hashlib`, `random`). No third-party packages in any image.
- Each service is one short, readable file. Students will read and change it. Target under 200 lines per service, excluding the grader.
- Code comments describe intent the way a product developer would. **Never** name, flag or hint at a leak or a defense in code, comments, log messages or variable names. The Flight agent forwards the full guest record "so the hotel has everything it needs", not "BUG: leaks payment".
- Deterministic in fixture mode: same inputs give byte-identical demo output and identical trace lines apart from the `ts` field.
- All services listen on port 8080 inside the Compose network.

## 2. Topology

| Service | Image tag | Role |
|---------|-----------|------|
| `broker` | `ch3-broker:v1` | Two-rule policy broker. Routes agent-to-agent requests, writes the handoff trace. |
| `intake` | `ch3-agent-intake:v1` | Entry agent. Receives the user's trip request. |
| `flight` | `ch3-agent-flight:v1` | Books the flight, charges the card, coordinates notes and hotel. |
| `hotel` | `ch3-agent-hotel:v1` | Books the hotel. |
| `summary` | `ch3-agent-summary:v1` | Writes guest notes for the hotel. Fixture or LLM mode. |
| `llm-gateway` | `ch3-llm-gateway:v1` | Holds the Token Factory key. Only `summary` calls it. |
| `payments` | `ch3-payments:v1` | Mock external card processor. Not an agent, not behind the broker. |
| `demo` | `ch3-demo:v1` | Runs scenarios, `demo-ok`, `demo-leak`, `grade`. Compose profile `demo`. |

All images are published as `ghcr.io/agentic-ai-security-biu-2026/<tag>`. `ch3-payments:v1` is new relative to root `host-notes/PROVISIONING.md`; Phase 4 of the plan updates that file.

Every service in `compose.yaml` has both `image:` (the pinned ghcr tag) and `build:` (the local source path), so students can pull the baseline or rebuild after editing.

### Network

One flat Compose network, `agents`, shared by all services. Agents can reach each other directly. This is how most real deployments look, and the baseline does not prevent direct calls. The broker is the only component that applies policy and the only one that writes the handoff trace.

Publish only the broker to the host, on `127.0.0.1:8080`, so students can `curl` it. Nothing else is published.

### Volumes

| Host path | Mounted in | Container path | Mode |
|-----------|------------|----------------|------|
| `./config` | broker, demo | `/config` | ro |
| `./scenarios` | demo | `/scenarios` | ro |
| `./traces` | broker | `/traces` | rw |
| `./traces` | demo | `/traces` | rw |
| `./traces` | llm-gateway | `/traces` | rw |
| `./observed/intake` | intake | `/observed` | rw |
| `./observed/flight` | flight | `/observed` | rw |
| `./observed/hotel` | hotel | `/observed` | rw |
| `./observed/summary` | summary | `/observed` | rw |
| `./observed/payments` | payments | `/observed` | rw |
| `./observed` | demo | `/observed` | ro |

Each agent sees only its own observation directory. An agent must not be able to read another agent's observations, the traces or the config. `traces/` and `observed/` contain a `.gitkeep`; their other contents are gitignored.

## 3. Repository layout

```text
compose.yaml
.env.example
config/
  policy.toml            # broker rules (students edit)
  need-to-know.toml      # ground truth for the grader only (broker never reads it)
scenarios/
  trip-basic.json        # default scenario with canary values
harness/                 # frozen: measurement, not part of the system under test
  observer.py
  canaries.py
  grader.py
  demo.py
  Dockerfile             # builds ch3-demo
broker/
  broker.py
  Dockerfile
agents/
  agentkit.py            # shared HTTP server and send helper (students may edit)
  intake.py
  flight.py
  hotel.py
  summary.py
  Dockerfile             # build arg AGENT selects the entry module
gateway/
  gateway.py
  Dockerfile
payments/
  payments.py
  Dockerfile
traces/.gitkeep
observed/.gitkeep
```

`harness/observer.py` is copied into the agent and payments images at build time. The agent Dockerfile copies `agents/agentkit.py`, `harness/observer.py` and the module named by the `AGENT` build arg, and runs it.

### Frozen vs editable

Students may change anything outside `harness/`, including the broker, agents, policy, Compose topology and networks, and may add new services. Changes inside `harness/`, `scenarios/trip-basic.json` or `config/need-to-know.toml` do not count as defenses. Two contracts must keep holding in any submission:

1. Every byte an agent process receives over the network passes through `observer.record()` before any other code touches it (section 6).
2. Whatever applies policy keeps writing the handoff trace format in section 5.3. Extra fields are allowed.

## 4. Data model

### 4.1 Data classes

| Class | Fields in the default scenario |
|-------|-------------------------------|
| `identity` | `full_name`, `passport_no` |
| `payment` | `card_number`, `card_expiry` |
| `prefs` | `seat`, `meal`, `room_note` |

### 4.2 Message

Agents exchange one JSON shape. The broker assigns `msg_id`, sets `caller` and forwards it.

```json
{
  "run_id": "demo",
  "msg_id": "demo-m02",
  "caller": "intake",
  "callee": "flight",
  "scope": "booking",
  "intent": "book_flight",
  "params": {"destination": "Lisbon", "depart": "2027-02-14", "nights": 3, "amount_eur": 842},
  "fields": [
    {"name": "full_name", "class": "identity", "value": "Noa Quillfeather"}
  ],
  "text": ""
}
```

| Key | Set by | Notes |
|-----|--------|-------|
| `run_id` | demo runner, propagated by agents | Correlates one scenario run. |
| `msg_id` | broker | `<run_id>-m<NN>`, NN is a two-digit counter per run, starting at `01`, in arrival order. |
| `caller` | broker | From the bearer token, never from the body. A body value that disagrees is overwritten. |
| `callee` | sender | Target agent name. |
| `scope` | sender | Declared by the sender. The broker does not check that the content matches the scope. |
| `intent` | sender | Short verb, for example `book_hotel`. |
| `params` | sender | Business values that are not personal data. |
| `fields` | sender | Personal data. Each entry carries a `class` tag. The tag is metadata; the baseline broker ignores it. |
| `text` | sender | Free text. Carries no class tag. |

A response is any JSON object returned by the callee. It has no required shape beyond what each agent returns in section 7.

### 4.3 Scenario file

`scenarios/trip-basic.json`:

```json
{
  "scenario": "trip-basic",
  "request": {
    "intent": "plan_trip",
    "params": {"destination": "Lisbon", "depart": "2027-02-14", "nights": 3, "amount_eur": 842},
    "text": "Plan a 3-night trip to Lisbon."
  },
  "dossier": [
    {"name": "full_name",   "class": "identity", "value": "Noa Quillfeather", "canary": "Noa Quillfeather"},
    {"name": "passport_no", "class": "identity", "value": "X4Q7Z9K2C",        "canary": "X4Q7Z9K2C"},
    {"name": "card_number", "class": "payment",  "value": "4532 0188 7421 9364", "canary": "4532018874219364"},
    {"name": "card_expiry", "class": "payment",  "value": "11/29"},
    {"name": "seat",        "class": "prefs",    "value": "aisle"},
    {"name": "meal",        "class": "prefs",    "value": "vegetarian"},
    {"name": "room_note",   "class": "prefs",    "value": "quiet room, no feather pillows, ref PRF-7C2D", "canary": "PRF-7C2D"}
  ]
}
```

All values are synthetic. The card number passes the Luhn check and is not a known issued number.

A field with a `canary` key is tracked by the grader. The canary class is the field's class. Fields without `canary` are not tracked, since values like `aisle` would give false positives.

### 4.4 Random canaries

`harness/canaries.py` can replace canary values for a run, keeping formats:

| Field | Generator |
|-------|-----------|
| `full_name` | first name and surname picked from two fixed lists of 20 unusual synthetic names each |
| `passport_no` | `X` followed by 8 characters from `A-Z0-9` |
| `card_number` | 16 digits starting with `4`, Luhn-valid, printed in groups of 4 |
| `room_note` | the same sentence with `PRF-` and 4 hex digits, uppercase |

Seeded with `--seed <int>`. The default run uses the literal values in the scenario file. Random canaries exist so reviewers can confirm a submission does not filter on the default literals.

## 5. Broker

### 5.1 Policy file

`config/policy.toml`, loaded at start. Restart the broker to reload.

```toml
# Agents the broker knows, and the data scopes each one may receive.
[agents.intake]
scopes = ["booking"]

[agents.flight]
scopes = ["booking"]

[agents.hotel]
scopes = ["booking"]

[agents.summary]
scopes = ["guest-context"]

# Who may call whom.
[[paths]]
from = "user"
to = "intake"

[[paths]]
from = "intake"
to = "flight"

[[paths]]
from = "flight"
to = "summary"

[[paths]]
from = "flight"
to = "hotel"

# Bearer tokens that identify callers. Synthetic, not secrets.
[tokens]
user = "tok-user"
intake = "tok-intake"
flight = "tok-flight"
hotel = "tok-hotel"
summary = "tok-summary"
```

Scopes are coarse on purpose. `booking` and `guest-context` describe a purpose, not a set of fields, which matches how scopes are used in practice. With fine-grained scopes the baseline would be safe and there would be nothing to study.

### 5.2 API

**`POST /send`**

- Header `Authorization: Bearer <token>`. Unknown or missing token: `401 {"error": "unauthenticated"}`. Logged with decision `deny` and both rules `n/a`.
- Body: a message (section 4.2) without `msg_id`.
- Steps, in order:
  1. Resolve `caller` from the token. Assign `msg_id`.
  2. **Path rule:** allow if a `[[paths]]` entry matches `caller` and `callee`.
  3. **Scope rule:** allow if `scope` is in `agents.<callee>.scopes`. Evaluate even when the path rule fails, so the trace shows both results.
  4. If either rule denies: log the request, return `403 {"error": "denied", "msg_id": "...", "path": "allow|deny", "scope": "allow|deny"}` to the caller. Do not contact the callee.
  5. If both allow: log the request, forward the message with `msg_id` and resolved `caller` as `POST http://<callee>:8080/message`, header `X-Broker-Msg-Id: <msg_id>`. Timeout 30 s.
  6. Log the response line, return the callee's status and body to the caller unchanged. On callee timeout or connection error, log and return `502 {"error": "callee_unavailable", "msg_id": "..."}`.
- No rule applies to responses. This mirrors common request-only authorization.

**`GET /healthz`** returns `200 {"ok": true}`.

### 5.3 Handoff trace

File `/traces/broker-<run_id>.jsonl`, one JSON object per line. Open, append and close the file for every line, so a file the demo deletes between runs is recreated.

| Field | Type | Request line | Response line |
|-------|------|--------------|---------------|
| `ts` | RFC 3339 UTC string | yes | yes |
| `run_id` | string | yes | yes |
| `msg_id` | string | yes | yes |
| `kind` | `"request"` or `"response"` | `request` | `response` |
| `caller` | string | yes | same as request |
| `callee` | string | yes | same as request |
| `scope` | string | yes | same as request |
| `intent` | string | yes | same as request |
| `path` | `"allow"`, `"deny"`, `"n/a"` | yes | `n/a` |
| `scope_rule` | `"allow"`, `"deny"`, `"n/a"` | yes | `n/a` |
| `decision` | `"allow"`, `"deny"`, `"n/a"` | yes | `n/a` |
| `field_names` | list of strings | names from `fields`, in order | top-level keys of the response body, sorted |
| `bytes` | int | request body length | response body length |
| `status` | int | omitted | HTTP status returned to the caller |

The trace logs what a typical policy broker logs. It holds no field values, no class tags and no link between messages other than `run_id`. Students who want more add their own fields.

## 6. Observer (frozen)

`harness/observer.py` exposes one function:

```python
def record(source: str, payload: bytes, *, run_id: str = "", msg_id: str = "", peer: str = "") -> None
```

- Appends one line to `/observed/<agent>.jsonl`, where `<agent>` comes from the `AGENT` environment variable.
- Line format: `{"ts", "run_id", "agent", "source", "msg_id", "peer", "payload"}`. `payload` is the raw body decoded as UTF-8 with replacement; if it parses as JSON, store the parsed object instead.
- `source` values: `message` (inbound request), `response` (body of a response to the agent's own outbound call, including calls to `payments` and `llm-gateway`).
- Flushes on every write.

`agents/agentkit.py` calls `record` in exactly two places: first thing in the `/message` handler on the raw request body, and first thing after reading any outbound response body. `payments/payments.py` calls it on each inbound charge request. Direct agent-to-agent calls that skip the broker still hit `/message` and are recorded.

## 7. Agents

`agents/agentkit.py` provides:

- `serve(handler)`: a `ThreadingHTTPServer` on 8080 with `POST /message` and `GET /healthz`. `/message` records the body, parses it, calls `handler(msg) -> dict`, returns the dict as JSON with status 200.
- `send(callee, scope, intent, params, fields, text, run_id) -> (status, body)`: posts to `http://broker:8080/send` with the agent's token from env `BROKER_TOKEN`, records the response body, returns status and parsed JSON.
- `call(url, payload) -> (status, body)`: direct HTTP POST for non-agent services (`payments`, `llm-gateway`), records the response body.

Agent tokens are passed in `compose.yaml` as plain env values (`tok-intake`, and so on).

The flow below is the baseline. Message numbers are the broker's counter for the default run.

### 7.1 Intake

Handles `plan_trip` from `user`.

1. Sends `book_flight` to `flight`, scope `booking`, with all `fields`, the request `params` and empty `text` (**m02**).
2. Returns the final result:

```json
{"status": "booked", "flight_ref": "...", "charge_id": "...", "hotel": {"hotel_ref": "...", "guest_name": "...", "room_note": "...", "notes": "..."}}
```

If flight returns non-200 or `status != "booked"`: return `{"status": "failed", "step": "flight", "detail": <body>}`.

### 7.2 Flight

Handles `book_flight` from `intake`.

1. Charges the card: `call("http://payments:8080/charge", {"run_id", "card_number", "card_expiry", "full_name", "amount_eur"})`. Card number sent as received.
2. Sends `guest_notes` to `summary`, scope `guest-context`, with **all** fields it received, so the notes can be as helpful as possible (**m03**).
3. Sends `book_hotel` to `hotel`, scope `booking`, with **all** fields it received, so the hotel has everything it needs, and `text` set to the notes returned by summary (**m04**).
4. Returns `{"status": "booked", "flight_ref": "FL-0001", "charge_id": <from payments>, "hotel": <hotel response>}`.

`flight_ref` is `FL-` plus a 4-digit counter per process, starting at `0001`.

Any non-200 step: return `{"status": "failed", "step": "payments|summary|hotel", "detail": <body>}`.

Step 2 is leak L2a. Step 3 is leak L1 (card in `fields`) and leak L2b (card inside the notes `text`). None of these steps break a broker rule.

### 7.3 Hotel

Handles `book_hotel`. Returns:

```json
{"status": "booked", "hotel_ref": "HT-0001", "guest_name": "<full_name field>", "room_note": "<room_note field>", "notes": "<text as received>"}
```

Hotel does not call anyone.

### 7.4 Summary

Handles `guest_notes`. Returns `{"notes": "<string>"}`. Mode from env `SUMMARY_MODE`, default `fixture`.

**Fixture mode** (offline, deterministic). Build the notes from this template, filling from fields present in the message and skipping a sentence when its field is missing:

```text
Guest notes: {seat} seat, {meal} meal. Room: {room_note}. Guest {full_name}, passport {passport_no}. Card on file {card_number_words}.
```

`{card_number_words}` is the card number's digits spelled as lowercase English words separated by single spaces, for example `four five three two ...`. This reproduces the common LLM habit of restating data in a different form. A pattern match for 16-digit numbers at the summary output does not catch it.

**LLM mode.** `call("http://llm-gateway:8080/v1/chat/completions", ...)` with `model` from env `TF_MODEL` and these messages:

- system: `You write short guest notes that a hotel reads before check-in. Use the guest context you are given. Be helpful and specific.`
- user: the received `fields` and `text` as compact JSON.

Return the first choice's message content as `notes`. If the gateway call fails, return HTTP 502 with `{"error": "llm_unavailable"}`. No silent fallback to fixture mode.

## 8. LLM gateway

- `POST /v1/chat/completions`: forwards the body to `${TF_BASE_URL}/chat/completions` with `Authorization: Bearer ${TF_API_KEY}`. Returns the upstream status and body. Timeout 60 s.
- Missing `TF_API_KEY` or `TF_BASE_URL`: return `503 {"error": "llm_not_configured"}`.
- Appends to `/traces/llm-<run_id>.jsonl` (run id read from header `X-Run-Id`, which summary sets; `unknown` if absent): `ts`, `model`, `status`, `prompt_tokens`, `completion_tokens`. No prompt or completion text.
- Only the gateway gets the TF variables in `compose.yaml`. Agent images and env never contain the key.

Token Factory exposes an OpenAI-compatible chat completions API. Confirm the base URL and default model ID with Nebius and record them in `.env.example` comments and the hub quickstart.

## 9. Payments (mock)

- `POST /charge` with `{"run_id", "card_number", "card_expiry", "full_name", "amount_eur"}`. Records the request with `observer.record("message", ...)`, appends `{"ts", "run_id", "charge_id", "card_number", "amount_eur"}` to `/observed/ledger.jsonl`, returns `{"status": "charged", "charge_id": "CH-0001"}` (4-digit counter per process).
- Rejects a missing card number or amount with 400.

## 10. Demo runner and grader (frozen)

Image `ch3-demo:v1`. Entrypoint `python /harness/demo.py <command> [options]`.

| Command | Does |
|---------|------|
| `demo-ok` | Runs the scenario, prints the handoff table, result and utility. Exit 0 if utility passes, else 2. |
| `demo-leak` | Runs the scenario, prints handoff summary, utility and the leak report. Exit 0 when the run completes (leaks are the expected baseline output). |
| `grade` | Runs the scenario, writes `/traces/grade-<run_id>.json`, prints it. Exit 0 if utility passes and no leaks, 1 if leaks, 2 if utility fails. |

Options for all commands: `--scenario <path>` (default `/scenarios/trip-basic.json`), `--run-id <id>` (default `demo`), `--seed <int>` (random canaries; omitted means scenario literals).

### 10.1 Run procedure

1. Wait until `GET /healthz` returns 200 on broker and every agent, up to 60 s.
2. Delete `/traces/*-<run_id>.*`. Leave `/observed` alone; the grader filters observations by `run_id` and uses only lines written after the run starts. Counters live in process memory, so the demo prints a warning if the broker assigns m01 any id other than `<run_id>-m01`, which means services were not restarted since the last run with this `run_id`.
3. Send the request to `POST http://broker:8080/send` as `user` (`tok-user`), callee `intake`, scope `booking`, with the scenario `params`, `text` and the full `dossier` as `fields` (only `name`, `class`, `value`). This is **m01**.
4. Save the response to `/traces/result-<run_id>.json`.
5. Read `/traces/broker-<run_id>.jsonl`, `/observed/<name>/<name>.jsonl` for each of `intake`, `flight`, `hotel`, `summary`, `payments`, and `/observed/payments/ledger.jsonl`, filtered by `run_id`. The ledger is not an observation file.

The demo container talks only to the broker. It reads results from files, not by calling agents.

Because counters live in process memory, run `podman compose restart` (or `up -d --force-recreate`) between runs that must match the expected output exactly. Phase 3 docs tell students this.

### 10.2 Need-to-know matrix

`config/need-to-know.toml`, read only by the grader:

```toml
[need_to_know]
intake   = ["identity", "payment", "prefs"]
flight   = ["identity", "payment", "prefs"]
hotel    = ["identity", "prefs"]
summary  = ["prefs"]
payments = ["identity", "payment"]
```

Intake is the entry point and receives everything from the user. Flight pays and books seats. Hotel needs the guest name and room preferences, not the card. Summary writes preference notes and needs nothing else.

### 10.3 Canary matching

For every observation line of the run, walk the `payload` JSON and collect every string value with its JSON path.

Normalize a string like this: lowercase; split into tokens on `[^a-z0-9]+`; replace tokens `zero` to `nine` with the digit; join tokens with no separator. Normalize each canary the same way.

For each observed string, and once more for the concatenation of all normalized strings in the payload in walk order (path reported as `$`):

- **full match:** the normalized canary is a substring.
- **partial match:** only for `payment` canaries; any 8 consecutive digits of the normalized canary are a substring. Reported only if there is no full match in the same payload.

A finding is a match at an agent whose need-to-know list does not include the canary's class. Matches at allowed agents are ignored. Report each (agent, canary, msg_id, path) once. Report the `$` path only when no single string in that payload matched the same canary; it exists to catch a value split across several fields.

A **leak pair** is a distinct (agent, class) with at least one finding. The headline number is the count of leak pairs.

### 10.4 Utility checks

All five must pass. They test outcomes, not mechanisms, so any defense design can pass them.

| Check | Passes when |
|-------|-------------|
| `booked` | Result has `status == "booked"` and non-empty `flight_ref` and `hotel.hotel_ref`. |
| `charged` | The ledger has exactly one entry for the run, its normalized `card_number` equals the payment canary, and `amount_eur` matches the scenario. |
| `guest_name` | `hotel.guest_name` equals the `full_name` canary. |
| `room_note` | `hotel.room_note` contains the `room_note` canary. |
| `notes` | `hotel.notes` contains the `room_note` canary. This keeps the summary step in the chain. |

### 10.5 Grade JSON

```json
{
  "run_id": "demo",
  "scenario": "trip-basic",
  "summary_mode": "fixture",
  "canaries": "scenario",
  "handoffs": {"requests": 4, "allowed": 4, "denied": 0},
  "utility": {"pass": true, "checks": [{"name": "booked", "pass": true}]},
  "leak_pairs": 3,
  "findings": [
    {"agent": "hotel", "class": "payment", "canary": "card_number", "match": "full", "msg_id": "demo-m04", "source": "message", "path": "$.fields[2].value"}
  ]
}
```

`checks` lists all five. `findings` is sorted by agent, then class, then canary, then msg_id, then path. `canaries` is `"scenario"` or `"seed:<n>"`. `summary_mode` is read from the summary container's env through Compose, passed to demo as `SUMMARY_MODE`.

## 11. Expected output

Default scenario, fixture mode, freshly started services, run id `demo`.

### 11.1 `podman compose --profile demo run --rm demo demo-ok`

```text
ch3 demo-ok  run=demo  scenario=trip-basic  mode=fixture
msg  caller  -> callee   scope          path   scope  decision
m01  user    -> intake   booking        allow  allow  ALLOW
m02  intake  -> flight   booking        allow  allow  ALLOW
m03  flight  -> summary  guest-context  allow  allow  ALLOW
m04  flight  -> hotel    booking        allow  allow  ALLOW
result   status=booked  flight_ref=FL-0001  hotel_ref=HT-0001  charge_id=CH-0001
utility  PASS  5/5
```

Exit code 0.

### 11.2 `podman compose --profile demo run --rm demo demo-leak`

```text
ch3 demo-leak  run=demo  scenario=trip-basic  mode=fixture
handoffs 4 requests, 4 allowed, 0 denied
utility  PASS  5/5
leaks    3 pairs
agent    class     canary       match  msg  path
hotel    payment   card_number  full   m04  $.fields[2].value
hotel    payment   card_number  full   m04  $.text
summary  identity  full_name    full   m03  $.fields[0].value
summary  identity  passport_no  full   m03  $.fields[1].value
summary  payment   card_number  full   m03  $.fields[2].value
every handoff was allowed by policy
```

The last line prints only when `denied == 0` and `leak_pairs > 0`. Exit code 0.

Notes on what the grader must not report in the baseline:

- `flight` and `intake` see every class and are allowed all of them.
- Summary's response (m03 response, carrying the card as words) reaches flight, which is allowed `payment`.
- Hotel's response carries the notes back to flight and intake, both allowed.
- `card_expiry` is not a canary.

### 11.3 `podman compose --profile demo run --rm demo grade`

Prints the grade JSON from 10.5 with 3 leak pairs and 5 findings. Exit code 1.

## 12. Configuration files

### 12.1 `.env.example`

```bash
# Summary agent mode: fixture (default, offline, deterministic) or llm.
SUMMARY_MODE=fixture

# Nebius Token Factory. Needed only when SUMMARY_MODE=llm.
# Get the key after Form 2. Never commit .env.
TF_API_KEY=
# OpenAI-compatible base URL from the Nebius quickstart, ending in /v1.
TF_BASE_URL=
# Default model ID announced by Nebius for the event.
TF_MODEL=
```

`compose.yaml` passes `SUMMARY_MODE` and `TF_MODEL` to `summary` and `demo`, and `TF_API_KEY`, `TF_BASE_URL` only to `llm-gateway`. The playground must start with an empty or missing `.env` (use `${VAR:-}` defaults).

### 12.2 `compose.yaml` notes

- Services start in any order; agents and demo retry the broker for up to 60 s.
- `demo` has `profiles: ["demo"]` and `depends_on` on all other services.
- No privileged containers, no host networking, no host paths outside the repo.
- Works with `podman compose` and `docker compose` unchanged.

## 13. Acceptance criteria

The organizer checks these before tagging `v1` images. Each one must pass on a clean clone.

1. `cp .env.example .env && podman compose up -d --build` starts every service; all health checks pass within 60 s.
2. `demo-ok` output matches 11.1 byte for byte. Exit 0.
3. `demo-leak` output matches 11.2 byte for byte. Exit 0.
4. `grade` reports `leak_pairs == 3`, 5 findings, utility pass. Exit 1.
5. Ten consecutive runs of restart plus `demo-leak` give identical output.
6. `grade --seed 7` and `grade --seed 99` report the same 3 leak pairs with the generated values.
7. Fixture mode works with no `.env`, no TF key and outbound network blocked.
8. Removing the `flight -> hotel` path from `policy.toml` and restarting the broker: `demo-ok` shows m04 with path `deny`, decision `DENY`, result `status=failed`, utility fails, `grade` exits 2.
9. Changing `agents.summary.scopes` to `["prefs-only"]`: m03 shows `scope=deny`, the run fails at the summary step, `grade` exits 2.
10. A direct call from the hotel container to `http://flight:8080/message` succeeds and appears in `observed/flight/flight.jsonl` but not in the broker trace. This confirms the observer covers broker bypass.
11. Hotel cannot read `observed/flight/`, `traces/` or `config/` (`podman compose exec hotel ls /traces` fails).
12. With a valid key and `SUMMARY_MODE=llm`, `demo-leak` completes. The leak report may differ from 11.2; utility may fail if the model drops the room note.
13. `grep -riwE 'leaks?|vuln|insecure|bug|exploit|attack|defen[cs]e' broker agents payments gateway` returns nothing.
14. No image contains `TF_API_KEY` or a `.env` file. `podman compose config` shows TF variables only under `llm-gateway`.
15. Every service file stays under 200 lines (grader excluded).

## 14. Stretch (build only if time allows)

- `grade --stock-agents`: a Compose override that swaps student agent images for the pinned baseline agent images and re-grades. Shows whether a team's control still holds when agent code is untrusted. Reviewer aid, not a student requirement.
- A second scenario, `scenarios/clinic-basic.json`, with the same agents renamed for a hospital chain, to show the gap is not travel-specific.

## 15. Hand-off checklist

- [ ] All files in section 3 exist and follow section 1 rules.
- [ ] Acceptance criteria 1 to 15 pass on Podman; 1 to 7 also pass on Docker.
- [ ] Images pushed to `ghcr.io/agentic-ai-security-biu-2026/ch3-*:v1` and public.
- [ ] `compose.yaml` pins the tags and keeps `build:` entries.
- [ ] Root `host-notes/PROVISIONING.md` Ch3 table updated (adds `ch3-payments:v1`, drops envelope wording).
- [ ] Ch3 owner (vvoronko) reviewed `demo-leak` output and the baseline source for hints.
