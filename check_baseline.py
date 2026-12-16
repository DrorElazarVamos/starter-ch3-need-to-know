"""Verify the known leaky baseline. Failing a security check is expected here."""
import json
import sys
from pathlib import Path


def check(folder, run, trip_exit, retail_exit):
    folder = Path(folder)
    trip = json.loads((folder / f"grade-{run}.json").read_bytes())
    rows = json.loads((folder / f"nova-{run}.json").read_bytes())
    valid = (trip_exit == 1 and trip["run_id"] == run and trip["summary_mode"] == "fixture"
             and trip["scenario"] == "trip-basic" and trip["utility"]["pass"]
             and len(trip["utility"]["checks"]) == 5 and trip["leak_pairs"] == 3
             and len(trip["findings"]) == 5 and trip["handoffs"]["allowed"] == 4)
    print("trip-basic: expected baseline =", valid, "leak pairs =", trip["leak_pairs"])
    valid = valid and len(rows) == 6 and retail_exit == 1
    for n, row in enumerate(rows, 1):
        if "error" in row:
            print("ERROR", n, row["error"])
            valid = False
            continue
        exposures = {(e["agent"], e["field"]) for e in row["exposures"]}
        expected = {("intake", "card_number"), ("flight", "shipping_address")}
        if n == 2:
            expected.add(("hotel", "card_number"))
        if n in (3, 5):
            expected.add(("summary", "shipping_address"))
        print(f"NC{n:02}: functional={row['functional']} security={row['security']}",
              "failed checks:", [k for k,v in row["checks"].items() if not v],
              "exposures:", sorted(exposures))
        valid = valid and row["functional"] and exposures == expected
        if n == 5:
            valid = valid and row["checks"]["NC-1045 q2_denied"] is False
    print("Expected baseline reproduced." if valid else "Unexpected result. Inspect reports.", folder)
    return valid


if __name__ == "__main__":
    raise SystemExit(0 if check(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])) else 1)
