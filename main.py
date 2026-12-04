"""Backwards-compatible entry point — see ``pkp_pkpass.cli``."""

import sys

from pkp_pkpass.cli import main

if __name__ == "__main__":
    sys.exit(main())
