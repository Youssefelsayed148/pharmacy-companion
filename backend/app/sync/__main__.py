"""Manual runs: python -m app.sync delta | reconcile"""
import json
import sys

from app.sync import service

COMMANDS = {"delta": service.run_delta, "reconcile": service.run_reconcile, "rules": service.run_rules}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        sys.exit("usage: python -m app.sync delta|reconcile|rules")
    print(json.dumps(COMMANDS[sys.argv[1]](), indent=2))
