# How to run an experiemtn 

# quick start

[-] start docker and set up containers
docker compose up -d
docker compose --profile experiments up -d airflow
[-] test run agents to insure the correct prompts are inserted
python agents/run.py --run-id test-1
[-] run exeperiment on smoke_screen
docker compose --profile experiments exec airflow  /
 airflow dags trigger ch3_experiment /
 -c '{"label": "smoke", "seeds": [1], "include_literals": false, "repeats": 1}'