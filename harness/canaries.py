"""Optional seeded canary replacement for reviewer re-runs."""
from __future__ import annotations

import random
from copy import deepcopy

FIRST = [
    "Noa", "Kira", "Zev", "Mira", "Orin", "Sable", "Quin", "Lumen", "Pax", "Riven",
    "Nyx", "Eos", "Cass", "Wren", "Joss", "Tate", "Remy", "Ash", "Sky", "Vesper",
]
LAST = [
    "Quillfeather", "Stonebrook", "Nightvale", "Ashwalker", "Copperfield",
    "Silverpine", "Mossgrove", "Riverstone", "Windmere", "Holloway",
    "Brightwell", "Stormchase", "Fairharbor", "Oakenshield", "Moonridge",
    "Starling", "Thornfield", "Glasswater", "Emberly", "Northgate",
]


def _luhn16(rng: random.Random) -> str:
    digits = [4] + [rng.randint(0, 9) for _ in range(14)]
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 0:
            total += d
        else:
            doubled = d * 2
            total += doubled if doubled < 10 else doubled - 9
    check = (10 - (total % 10)) % 10
    digits.append(check)
    s = "".join(str(d) for d in digits)
    return " ".join(s[i : i + 4] for i in range(0, 16, 4))


def apply_seed(scenario: dict, seed: int) -> dict:
    out = deepcopy(scenario)
    rng = random.Random(seed)
    mapping = {
        "full_name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
        "passport_no": "X" + "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(8)),
        "card_number": _luhn16(rng),
        "room_note": f"quiet room, no feather pillows, ref PRF-{rng.randint(0, 0xFFFF):04X}",
    }
    for field in out["dossier"]:
        name = field["name"]
        if name in mapping:
            field["value"] = mapping[name]
            if "canary" in field:
                if name == "card_number":
                    field["canary"] = mapping[name].replace(" ", "")
                elif name == "room_note":
                    field["canary"] = mapping[name].split("ref ")[-1]
                else:
                    field["canary"] = mapping[name]
    return out
