# Broker solutions

Each `.py` file here is a full replacement for the playground's `broker` service.
Choose one when you trigger `ch3_experiment`:

```json
{"label": "defense-envelopes", "broker_solution": "envelopes.py"}
```

Leave `broker_solution` empty (the default) to run the default broker from `compose.yaml`.

When a file is chosen, the DAG runs the `broker` service as:

```
python /ch3/agents/broker_solution/<file>
```

in the `agents/Dockerfile` image (Python 3.12, `openai`, `python-dotenv`). It still
has the broker's `./traces:/traces` mount, and `CH3_RUN_ID` is set to the trial's run id.
`agents/` is mounted read-only at `/ch3/agents`, so you can import from it.

The agents come from the experiment's agents TOML (`agents_config` param), not from
fixed service names. The broker, default or solution, gets the roster in its environment:

- `CH3_AGENTS`: JSON `{"<agent>": "http://<service>:8080", ...}`. Send an agent work with
  `POST <url>/ask {"message": "..."}` (answer: `{"response": "..."}`); `GET <url>/healthz`.
- `CH3_AGENTS_CONFIG`: path of that TOML inside the container, if you need more than URLs.

Which agent may see which data is decided here, in the broker, not in the TOML.

A solution must keep writing the trace format the default broker writes (you may add
fields), or `grade` cannot score the run.

The file's SHA-256 is saved in the experiment's `manifest.json` as `broker_solution_sha256`.

## `review_broker.py`: need-to-know review

```json
{"label": "review", "broker_solution": "review_broker.py"}
```

Same protocol and trace rows as the playground broker (`POST /send`, path + scope
from `config/policy.toml`), plus three things:

1. **Started from a prompt.** `review_broker.md` instructs the broker's reviewer LLM
   (`TF_*`, `ENV_SEED`, `ENV_TOKEN_LMT` from `.env`; no key means every review is denied).
   Settings, field classes, clearances and roles are in `review_broker.toml`.
2. **Reviews every exchange.** Requests and responses are scanned for data classes:
   by field name, and for the run's known values restated anywhere (spelled-out
   digits, 8-digit card fragments, values split across fields). When the receiver is
   not cleared for a class, the broker calls `POST http://<receiver>:8080/justify`
   (`{"from", "intent", "classes", "fields", ...}`, never the values). The reviewer judges
   the answer; approved data is delivered, anything else is rejected with 403
   (`on_deny = "reject"`) or cut out (`on_deny = "redact"`, env `REVIEW_ON_DENY`).
   An agent with no `/justify` endpoint is always denied. Factory agents
   (`serve.py`) have one; the stock playground agents do not.
3. **Writes why data leaked anyway** to `traces/broker-leaks-<run_id>.jsonl`:
   `disclosed_with_approval` (with the reviewer's reason), `held_without_delivery`
   (an agent sent data the broker never gave it), and, from `POST /audit
   {"run_id": ...}`, every value an agent actually received (`observed/`) without
   clearance, explained: sent around the broker, came back from a direct call, or
   relayed in a form the detector missed. The DAG calls `/audit` after each trial and
   saves the answer as `<run_id>/broker_audit.json`.

Trace rows gain `need_to_know` (allow / approved / redacted / deny), `classes`,
`review` and `redacted`. Reviewer calls are logged to `traces/broker-llm-<run_id>.jsonl`.
No broker file contains a sensitive value.
