"""Launch the project as local processes without Docker or a paid model."""
import os
import socket
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from check_baseline import check

ROOT = Path(__file__).resolve().parent
SERVICES = "broker intake flight hotel summary payments llm-gateway".split()


def stage(folder, ports, out):
    # Translate Compose DNS, binds and absolute mounts in temporary files only.
    destinations = {name: f"http://127.0.0.1:{port}/message" for name, port in ports.items()}
    mounts = dict(traces=out, observed=out/"observed", config=ROOT/"config", scenarios=ROOT/"scenarios")
    for package in ("agents", "broker", "payments", "gateway", "harness"):
        for path in (ROOT / package).glob("*.py"):
            code = path.read_text(encoding="utf8")
            for host, port in ports.items():
                code = code.replace(f"http://{host}:8080", f"http://127.0.0.1:{port}")
            code = code.replace('f"http://{callee}:8080/message"', repr(destinations) + "[callee]")
            code = code.replace('("0.0.0.0", 8080)', '("127.0.0.1", int(os.environ["LOCAL_PORT"]))')
            if path.name == "demo.py":
                for key, mount in mounts.items():
                    code = code.replace('"/' + key, '"' + mount.as_posix())
            (folder / path.name).write_text(code, encoding="utf8")


def main():
    run = "local-" + uuid.uuid4().hex[:12]
    out = ROOT / "traces" / run
    out.mkdir(parents=True)
    print("Evidence:", out, flush=True)
    sockets = [socket.socket() for _ in SERVICES]
    try:
        for sock in sockets:
            sock.bind(("127.0.0.1", 0))
        ports = {name: sock.getsockname()[1] for name, sock in zip(SERVICES, sockets)}
    finally:
        for sock in sockets:
            sock.close()
    env = dict(os.environ, SUMMARY_MODE="fixture", NO_PROXY="*", TF_API_KEY="", TF_MODEL="",
               CONFIG_DIR=str(ROOT/"config"), TRACE_DIR=str(out), PYTHONUTF8="1")
    processes = []
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        stage(folder, ports, out)
        try:
            for name, port in ports.items():
                obs = out/"observed"/name
                obs.mkdir(parents=True)
                local = dict(env, AGENT=name, LOCAL_PORT=str(port), OBSERVED_DIR=str(obs), BROKER_TOKEN="tok-"+name)
                script = "gateway.py" if name == "llm-gateway" else name + ".py"
                processes.append(subprocess.Popen([sys.executable, script], cwd=folder, env=local))
            codes = []
            for command in [["demo.py","grade","--seed","1"], ["novacart.py"]]:
                result = subprocess.run([sys.executable, *command, "--run-id", run],
                                        cwd=folder, env=env, timeout=180, stdout=subprocess.PIPE)
                (out / (command[0]+".stdout")).write_bytes(result.stdout)
                codes.append(result.returncode)
            if any(p.poll() is not None for p in processes):
                raise RuntimeError("A service stopped unexpectedly")
            return check(out, run, *codes)
        finally:
            for proc in processes:
                if proc.poll() is None:
                    proc.terminate()
                proc.wait()


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
