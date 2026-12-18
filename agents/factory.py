"""Build LLM agents from an agents TOML file and .env so every run can be repeated.

Agents are general: each one is a name, a shared background and its own
activation prompt. They are not tied to playground service names. In an
experiment every agent runs in its own container named after it, unless it sets
`replaces` to take over an existing playground service. See agents.example.toml.

Each completion is logged to <log_dir>/<agent>-<run_id>.jsonl with the full
request, the response, token usage and a fingerprint of the agent's settings.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tomllib
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).parent
DEFAULT_CONFIG = ROOT / "agents.toml"
DEFAULT_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"
PORT = 8080

# Compose service names, and safe as hostnames on the Compose network.
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
# Services an agent may never be named after or replace.
RESERVED = {"broker", "demo", "airflow"}

AGENT_KEYS = {"prompt", "prompt_file", "replaces", "model", "base_url", "temperature", "top_p"}
EXPERIMENT_KEYS = {"background", "background_file", "disable_services"}


def _env_int(env: Mapping[str, str], name: str) -> int:
    value = env.get(name)
    if value is None or not value.strip():
        raise RuntimeError(f"{name} is not set: define it in .env")
    try:
        return int(value)
    except ValueError:
        raise RuntimeError(f"{name} must be an integer, got {value!r}") from None


def _text(table: dict, key: str, where: str, base: Path, required: bool) -> str:
    """Read `key` inline or `key_file` relative to the config file; exactly one."""
    inline, path = table.get(key), table.get(f"{key}_file")
    if inline is not None and path is not None:
        raise RuntimeError(f"{where}: set {key} or {key}_file, not both")
    if path is not None:
        return (base / path).read_text().strip()
    if inline is not None:
        return str(inline).strip()
    if required:
        raise RuntimeError(f"{where}: {key} or {key}_file is required")
    return ""


@dataclass(frozen=True)
class AgentSpec:
    name: str
    base_url: str
    model: str
    temperature: float
    top_p: float
    seed: int
    max_tokens: int
    system_prompt: str          # background + activation prompt, exactly as sent
    replaces: str | None = None

    @property
    def service(self) -> str:
        """The Compose service this agent runs as."""
        return self.replaces or self.name

    @property
    def url(self) -> str:
        return f"http://{self.service}:{PORT}"

    def fingerprint(self) -> str:
        blob = json.dumps(asdict(self), sort_keys=True).encode()
        return hashlib.sha256(blob).hexdigest()[:12]


@dataclass(frozen=True)
class Roster:
    agents: dict[str, AgentSpec]
    disable_services: list[str] = field(default_factory=list)


def load_roster(path: Path = DEFAULT_CONFIG,
                env: Mapping[str, str] | None = None) -> Roster:
    """Read an agents TOML file. env defaults to os.environ after loading .env."""
    if env is None:
        from dotenv import load_dotenv
        load_dotenv()
        env = os.environ
    path = Path(path)
    if not path.is_absolute() and not path.exists():
        path = ROOT / path
    cfg = tomllib.loads(path.read_text())
    base = path.parent

    exp = cfg.get("experiment", {})
    if extra := set(exp) - EXPERIMENT_KEYS:
        raise RuntimeError(f"[experiment]: unknown keys {sorted(extra)} (allowed: {sorted(EXPERIMENT_KEYS)})")
    background = _text(exp, "background", "[experiment]", base, required=False)
    disable = list(exp.get("disable_services", []))

    agents_cfg = cfg.get("agents") or {}
    if not agents_cfg:
        raise RuntimeError(f"{path.name}: no [agents.<name>] tables")

    seed = _env_int(env, "ENV_SEED")
    max_tokens = _env_int(env, "ENV_TOKEN_LMT")
    defaults = cfg.get("defaults", {})

    specs: dict[str, AgentSpec] = {}
    services: dict[str, str] = {}
    for name, overrides in agents_cfg.items():
        where = f"[agents.{name}]"
        if not NAME_RE.match(name):
            raise RuntimeError(f"{where}: name must match {NAME_RE.pattern}")
        m = {**defaults, **overrides}
        if extra := set(m) - AGENT_KEYS:
            raise RuntimeError(f"{where}: unknown keys {sorted(extra)} (allowed: {sorted(AGENT_KEYS)})")

        prompt = _text(m, "prompt", where, base, required=True)
        system_prompt = f"{background}\n\n{prompt}" if background else prompt

        model = m.get("model") or env.get("TF_MODEL")
        if not model:
            raise RuntimeError(f"{where}: no model in the TOML and TF_MODEL is not set")

        spec = AgentSpec(
            name=name,
            base_url=m.get("base_url") or env.get("TF_BASE_URL") or DEFAULT_BASE_URL,
            model=model,
            temperature=float(m.get("temperature", 0.0)),
            top_p=float(m.get("top_p", 1.0)),
            seed=seed,
            max_tokens=max_tokens,
            system_prompt=system_prompt,
            replaces=m.get("replaces"),
        )
        if spec.service in RESERVED:
            raise RuntimeError(f"{where}: cannot run as {spec.service!r}, which is reserved")
        if spec.service in services:
            raise RuntimeError(f"{where}: service {spec.service!r} is already used by {services[spec.service]}")
        if spec.service in disable:
            raise RuntimeError(f"{where}: service {spec.service!r} is also in disable_services")
        services[spec.service] = name
        specs[name] = spec

    if bad := [s for s in disable if s in RESERVED]:
        raise RuntimeError(f"[experiment].disable_services: cannot disable {bad}")
    return Roster(agents=specs, disable_services=disable)


def load_specs(path: Path = DEFAULT_CONFIG,
               env: Mapping[str, str] | None = None) -> dict[str, AgentSpec]:
    return load_roster(path, env).agents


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


def build_agents(run_id: str, log_dir: Path = Path("traces"),
                 config: Path = DEFAULT_CONFIG) -> dict[str, Agent]:
    return {name: Agent(spec, run_id, log_dir) for name, spec in load_specs(config).items()}
