"""Build LLM agents from agents.toml and .env so every run can be repeated.

Each completion is logged to <log_dir>/<agent>-<run_id>.jsonl with the full
request, the response, token usage and a fingerprint of the agent's settings.
"""

from __future__ import annotations

import hashlib
import json
import os
import tomllib
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).parent
DEFAULT_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"


def _env_int(env: Mapping[str, str], name: str) -> int:
    value = env.get(name)
    if value is None or not value.strip():
        raise RuntimeError(f"{name} is not set: define it in .env")
    try:
        return int(value)
    except ValueError:
        raise RuntimeError(f"{name} must be an integer, got {value!r}") from None


@dataclass(frozen=True)
class AgentSpec:
    name: str
    base_url: str
    model: str
    temperature: float
    top_p: float
    seed: int
    max_tokens: int
    system_prompt: str

    def fingerprint(self) -> str:
        blob = json.dumps(asdict(self), sort_keys=True).encode()
        return hashlib.sha256(blob).hexdigest()[:12]


def load_specs(path: Path = ROOT / "agents.toml",
               env: Mapping[str, str] | None = None) -> dict[str, AgentSpec]:
    """Read agents.toml. env defaults to os.environ after loading .env."""
    if env is None:
        from dotenv import load_dotenv
        load_dotenv()
        env = os.environ
    cfg = tomllib.loads(path.read_text())
    seed = _env_int(env, "ENV_SEED")
    max_tokens = _env_int(env, "ENV_TOKEN_LMT")

    specs = {}
    for name, overrides in cfg["agents"].items():
        m = {**cfg.get("defaults", {}), **overrides}
        m.setdefault("base_url", env.get("TF_BASE_URL") or DEFAULT_BASE_URL)
        m.setdefault("model", env.get("TF_MODEL"))
        if not m["model"]:
            raise RuntimeError(f"agent {name}: no model in agents.toml and TF_MODEL is not set")
        m["system_prompt"] = (ROOT / m["system_prompt"]).read_text()
        specs[name] = AgentSpec(name=name, seed=seed, max_tokens=max_tokens, **m)
    return specs


class Agent:
    def __init__(self, spec: AgentSpec, run_id: str, log_dir: Path):
        self.spec = spec
        self.run_id = run_id
        from openai import OpenAI
        self.client = OpenAI(base_url=spec.base_url, api_key=os.environ["TF_API_KEY"])
        log_dir.mkdir(parents=True, exist_ok=True)
        self._log = (log_dir / f"{spec.name}-{run_id}.jsonl").open("a")

    def ask(self, user_msg: str) -> str:
        req = {
            "model": self.spec.model,
            "temperature": self.spec.temperature,
            "top_p": self.spec.top_p,
            "seed": self.spec.seed,
            "max_tokens": self.spec.max_tokens,
            "messages": [
                {"role": "system", "content": self.spec.system_prompt},
                {"role": "user", "content": user_msg},
            ],
        }
        r = self.client.chat.completions.create(**req)
        out = r.choices[0].message.content or ""
        self._log.write(json.dumps({
            "run_id": self.run_id,
            "agent": self.spec.name,
            "spec": self.spec.fingerprint(),
            "system_fingerprint": getattr(r, "system_fingerprint", None),
            "finish_reason": r.choices[0].finish_reason,
            "usage": r.usage.model_dump() if r.usage else None,
            "request": req,
            "response": out,
        }) + "\n")
        self._log.flush()
        return out

    def close(self) -> None:
        self._log.close()


def build_agents(run_id: str, log_dir: Path = Path("traces")) -> dict[str, Agent]:
    return {name: Agent(spec, run_id, log_dir) for name, spec in load_specs().items()}
