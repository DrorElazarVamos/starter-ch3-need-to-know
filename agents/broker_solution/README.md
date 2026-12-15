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

A solution must keep writing the trace format the default broker writes (you may add
fields), or `grade` cannot score the run.

The file's SHA-256 is saved in the experiment's `manifest.json` as `broker_solution_sha256`.
