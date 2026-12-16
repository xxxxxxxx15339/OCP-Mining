"""Run the local audit in stage order with fail-fast validation."""

from data_audit import audit
from figures import plots
from parity import parity
from verify import verify


def main() -> None:
    audit()
    parity()
    plots()
    verify()


if __name__ == "__main__":
    main()
