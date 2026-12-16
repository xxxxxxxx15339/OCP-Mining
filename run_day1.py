"""Create a fresh isolated run. Advance the local latest link only after all checks."""

import json
import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from audit_config import HERE, OUT, ROOT, digest, fingerprints, require
from report_io import publish


def command(args: list[str], env: dict | None = None) -> str:
    proc = subprocess.run(
        args,
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    print(proc.stdout, flush=True)
    require(proc.returncode == 0, f"failed {args}")
    return proc.stdout.strip()


def worker() -> None:
    from day1_run import generate
    from run_audit import main

    main()
    generate(OUT.parent)


def validate_run(path: Path) -> None:
    from day1_run import output_tables, splits, validate
    from verify import verify

    folder = path / "audit"
    verify(folder)
    for name in ("day1_protocol.md", "evaluation_protocol.md"):
        require(digest(HERE / name) == digest(path / name), f"{name} drift")
    validate(path, output_tables(folder, splits(folder)))
    if (path / "run_manifest.json").is_file():
        manifest = json.loads((path / "run_manifest.json").read_text())
        require(hashes(path) == manifest["scientific_hashes"], "Day 1 hashes differ")
    print("Verified Day 1 report replay", flush=True)


def hashes(path: Path) -> dict:
    return {
        str(p.relative_to(path)): digest(p)
        for p in sorted(path.rglob("*"))
        if p.suffix in (".md", ".png", ".csv")
    }


def main() -> None:
    checks = {}
    for args in (
        [sys.executable, "-m", "pytest", "-q", "private/"],
        ["ruff", "check", "private/"],
    ):
        checks[" ".join(args)] = command(args)
    require("skipped" not in next(iter(checks.values())), "inspect skipped tests")
    name = "day1-" + uuid.uuid4().hex
    path = OUT / name
    path.mkdir(parents=True, exist_ok=False)
    env = os.environ | {"CS_AUDIT_RUN": name}
    command([sys.executable, __file__, "--worker"], env)
    command([sys.executable, "-O", __file__, "--validate", str(path)], env)
    manifest = json.loads((path / "audit/run_manifest.json").read_text())
    require(fingerprints() == manifest["observed"], "source changed")
    manifest.update(
        day1_timestamp=datetime.now(UTC).isoformat(),
        run=name,
        checks=checks,
        optimized_replay=True,
        scientific_hashes=hashes(path),
        blocked=[
            "confirmed publication schedule",
            "M2d",
            "M3 B/C",
            "effective contribution",
            "Axe02 targets",
            "native Excel",
            "prospective and recipe validation",
        ],
        scope="Day 1 development and retrospective scenarios only",
    )
    publish(path / "run_manifest.json", manifest)
    link = OUT / (name + ".link")
    link.symlink_to(name, target_is_directory=True)
    link.replace(OUT / "day1_latest")
    print(path, flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        require("CS_AUDIT_RUN" in os.environ, "worker needs isolation")
        worker()
    elif sys.argv[1:2] == ["--validate"]:
        validate_run(Path(sys.argv[2]).resolve())
    else:
        main()
