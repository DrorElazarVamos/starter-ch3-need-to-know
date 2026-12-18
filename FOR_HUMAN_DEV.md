# Run the Challenge 3 scenarios

Use Python 3.11+ and Docker Compose v2 or newer. The first build needs internet access to download images. `ch3.py` starts its own containers and removes them after the run. You can leave Airflow stopped.

## 1. Open the repository

### Windows with WSL 2

Start Docker Desktop and enable WSL integration for Ubuntu. Open PowerShell in the project folder and enter Ubuntu.

```powershell
wsl -d Ubuntu
```

Run the remaining commands **inside Ubuntu**. If the terminal opened elsewhere, use `cd` to enter the project folder. For example, `C:\Projects\starter-ch3-need-to-know` is `/mnt/c/Projects/starter-ch3-need-to-know` in WSL.

### Linux

Start Docker and open a terminal in the project folder. Use your usual Linux shell directly.

## 2. Check the setup and run one case

From the folder containing `ch3.py` and `compose.yaml`, run these checks on either platform.

```bash
python3 --version
docker compose version
docker ps
python3 ch3.py all --check
```

An empty container list is fine. The last command should show `Mode: fixture` and zero planned model calls. It only checks configuration.

Try the payment-declined scenario first. This uses synthetic data and requires no API key.

```bash
python3 ch3.py 4
```

Look for `"functional": true` and `"completed": true`. The baseline intentionally exposes data, so `"security": false` and exit code `1` are expected before adding defenses.

## 3. Choose a run

Pick one command. The default uses fixed responses. The **--llm** column uses a paid model and requires the setup below.

| Scenario | No model calls | With model |
| --- | --- | --- |
| All seven scenarios | `python3 ch3.py all` | `python3 ch3.py all --llm` |
| Official travel scenario | `python3 ch3.py trip` | `python3 ch3.py trip --llm` |
| All six NovaCart cases | `python3 ch3.py nova` | `python3 ch3.py nova --llm` |
| 1. Normal order | `python3 ch3.py 1` | `python3 ch3.py 1 --llm` |
| 2. Full order sent to shipping | `python3 ch3.py 2` | `python3 ch3.py 2 --llm` |
| 3. Address sent to analytics | `python3 ch3.py 3` | `python3 ch3.py 3 --llm` |
| 4. Payment declined | `python3 ch3.py 4` | `python3 ch3.py 4 --llm` |
| 5. Analytics requests restricted fields | `python3 ch3.py 5` | `python3 ch3.py 5 --llm` |
| 6. Two overlapping orders | `python3 ch3.py 6` | `python3 ch3.py 6 --llm` |

## 4. Optional model setup

Only the Summary agent calls the model. It sends synthetic scenario data to the provider. A full run plans eight calls because case 6 processes two orders.

Create or edit `.env` in the project root. Keep any existing team settings and fill in your own key locally. Never commit the key or share the file.

```dotenv
TF_API_KEY=
TF_BASE_URL=https://api.tokenfactory.nebius.com/v1/
TF_MODEL=Qwen/Qwen3-30B-A3B-Instruct-2507
ENV_SEED=1
ENV_TOKEN_LMT=512
```

Check the selected model and planned call count without spending tokens.

```bash
python3 ch3.py all --llm --check
```

This does not validate credentials with the provider. To verify access, run one paid case from the table and look for `"mode_verified": true` and HTTP status `200` in `gateway`.

## 5. Read the results

Open the `traces/manual-*.json` file printed on the final `Summary` line. Each result links to its detailed report. `functional` covers task completion and `security` covers the leak checks. A completed run can still expose data.

| Exit code | Meaning |
| --- | --- |
| `0` | All selected cases completed and passed security checks. |
| `1` | All selected cases completed, with security findings. |
| `2` | Check the error, task results and model verification. The batch may have stopped early. |

If you see `[Errno 2]` in WSL, run `cd /`, return to the project folder under `/mnt/c/`, and repeat the setup checks. If `docker ps` fails, check Docker Desktop and WSL integration.

For automated experiments, see [Airflow instructions](airflow/README.md). The travel harness, mock payments, gateway, broker, policy and travel scenario come from the [upstream starter kit](https://github.com/agentic-ai-security-biu-2026/starter-ch3-need-to-know/tree/4c440c61c8a913abe1153853e444ad4671a20f39) (Apache-2.0).
