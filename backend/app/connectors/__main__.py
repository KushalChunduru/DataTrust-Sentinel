"""CLI entry point: python -m connectors init > connections.yaml"""

import sys

from .config_schema import generate_template


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "init":
        print(generate_template())
    else:
        print("Usage: python -m connectors init > connections.yaml")
        sys.exit(1)


if __name__ == "__main__":
    main()
