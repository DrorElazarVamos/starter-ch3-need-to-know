# Run the Challenge 3 scenarios

Use Python 3.11+ and Docker Compose v2 or newer. The first build needs internet access to download images. `ch3.py` starts its own containers and removes them after the run. You can leave Airflow stopped.

[-] start docker and set up containers
docker compose up -d
docker compose --profile experiments up -d airflow
[-] test run agents to insure the correct prompts are inserted
python agents/run.py --run-id test-1
[-] run exeperiment on smoke_screen
docker compose --profile experiments exec airflow airflow dags trigger ch3_experiment -c '{"label": "smoke", "seeds": [1], "include_literals": false, "repeats": 1}'
