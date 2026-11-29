"""CLI: python -m expectations [--json]"""
import json
import sys
from dataclasses import asdict

from .engine import build_expected
from .table import TableRenderer


def main():
    expected = build_expected()
    if "--json" in sys.argv:
        print(json.dumps([asdict(e) for e in expected], indent=2, default=str))
        return
    print(TableRenderer().render_expected(expected))


if __name__ == "__main__":
    main()
