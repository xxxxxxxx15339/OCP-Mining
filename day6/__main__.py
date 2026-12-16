"""Run the development study in a fresh directory."""

import sys
from pathlib import Path

from .build import build
from .finish import finish

if __name__ == "__main__":
    out = Path(sys.argv[1])
    build(out)
    finish(out)
