"""Manual runs: python -m app.sync delta | reconcile | rules | check | benchmark"""
import json
import sys

from app.sync import check, service

COMMANDS = {"delta": service.run_delta, "reconcile": service.run_reconcile, "rules": service.run_rules,
            "check": check.check, "benchmark": check.benchmark}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        sys.exit("usage: python -m app.sync delta|reconcile|rules|check|benchmark")
    result = COMMANDS[sys.argv[1]]()
    print(json.dumps(result, indent=2, default=str))
    if sys.argv[1] == "check" and not result["ok"]:
        sys.exit(1)
