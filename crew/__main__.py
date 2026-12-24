"""Run the project agents:  python -m crew [review | test | cost | features | all]

They are free: plain checks with no language model. For deeper work, Claude Code has an agent of the same
name in .claude/agents that runs the check first and then reads the code.
"""
import sys
from importlib import import_module

AGENTS = ("review", "test", "cost", "features")


def main(names) -> int:
    failed = 0
    for name in names:
        print(f"\n{name.capitalize()} agent")
        for passed, message in import_module(f"crew.{name}").run():
            failed += passed is False
            print(f"  {'    ' if passed is None else 'ok  ' if passed else 'FIX '} {message}")
    print(f"\n{'Everything passed.' if not failed else f'{failed} to fix.'}")
    return min(failed, 1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    choice = sys.argv[1] if len(sys.argv) > 1 else "all"
    if choice != "all" and choice not in AGENTS:
        raise SystemExit(__doc__)
    raise SystemExit(main(AGENTS if choice == "all" else [choice]))
