"""Stage receipts are invalidated before work, including on failed reruns."""

import csv
import json
import time
import uuid
from pathlib import Path

from audit_config import OUT, digest, require


def write(name: str, rows: list[dict], out: Path = OUT) -> None:
    out.mkdir(exist_ok=True)
    fields = list(dict.fromkeys(k for row in rows for k in row))
    if name == "issues":
        fields = ["sheet", "row", "field", "status"]
    require(bool(fields), f"{name} has no schema")
    with (out / (name + ".csv")).open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def publish(path: Path, data: dict) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf8")
    temp.replace(path)


def begin(stage: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "run_manifest.json").unlink(missing_ok=True)
    path = OUT / ".execution.json"
    if stage == "audit":
        state = {"run": uuid.uuid4().hex, "started": time.time_ns()}
    else:
        state = json.loads(path.read_text())
        require("audit" in state, "audit incomplete")
        state.pop("figures", None)
        if stage == "parity":
            state.pop("parity", None)
    publish(path, state)


def finish(stage: str, reports: dict) -> None:
    path = OUT / ".execution.json"
    state = json.loads(path.read_text())
    state[stage] = {
        name: digest(OUT / name)
        for name in [k + (".png" if stage == "figures" else ".csv") for k in reports]
    }
    publish(path, state)
