"""Standard benchmark traffic scenarios for TRAFFIQ experiments.

Each scenario specifies:
    - duration: total simulation length in seconds (1800 s = 30 min)
    - description: plain-language summary
    - rates: dict mapping 'N', 'S', 'E', 'W' to either:
        * a constant arrival rate (veh/h), OR
        * a list of time-varying segments: [{"begin": s, "end": s, "rate": veh/h}, ...]
"""

from typing import Dict, Any

SCENARIO_DURATION = 1800

SCENARIOS: Dict[str, Dict[str, Any]] = {
    "normal": {
        "description": "Balanced moderate demand (400 veh/h per direction).",
        "duration": SCENARIO_DURATION,
        "rates": {
            "N": 400,
            "S": 400,
            "E": 400,
            "W": 400,
        },
    },
    "heavy": {
        "description": "Balanced heavy demand (550 veh/h per direction).",
        "duration": SCENARIO_DURATION,
        "rates": {
            "N": 550,
            "S": 550,
            "E": 550,
            "W": 550,
        },
    },
    "unequal": {
        "description": "Asymmetric demand: heavy N/S (700 veh/h), light E/W (200 veh/h).",
        "duration": SCENARIO_DURATION,
        "rates": {
            "N": 700,
            "S": 700,
            "E": 200,
            "W": 200,
        },
    },
    "surge": {
        "description": (
            "Base 300 veh/h all directions; N and S surge to 900 veh/h "
            "between t=600 s and t=1200 s, then return to 300 veh/h."
        ),
        "duration": SCENARIO_DURATION,
        "rates": {
            "N": [
                {"begin": 0, "end": 600, "rate": 300},
                {"begin": 600, "end": 1200, "rate": 900},
                {"begin": 1200, "end": 1800, "rate": 300},
            ],
            "S": [
                {"begin": 0, "end": 600, "rate": 300},
                {"begin": 600, "end": 1200, "rate": 900},
                {"begin": 1200, "end": 1800, "rate": 300},
            ],
            "E": 300,
            "W": 300,
        },
    },
    "light": {
        "description": "Balanced light (undersaturated) demand (250 veh/h per direction).",
        "duration": SCENARIO_DURATION,
        "rates": {
            "N": 250,
            "S": 250,
            "E": 250,
            "W": 250,
        },
    },
}

SCENARIO_ORDER = ["normal", "heavy", "unequal", "surge"]
