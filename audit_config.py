"""Frozen local protocol and independently recorded input baseline."""

import hashlib
import math
import os
import re
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "reports"
if run_id := os.environ.get("CS_AUDIT_RUN"):
    if not re.fullmatch(r"day1-[a-f0-9]{32}", run_id):
        raise ValueError("Invalid isolated audit run")
    OUT = OUT / run_id / "audit"
APPROVED = {
    "Data_to_Complete_hackathon.xlsx": "d1e71dff1cd2d7f08d8a8dbaad420081e65b13bf64bddd3f95e6b0a00fcd0c98",
    "dataset_01.xlsx": "fd9a3fa83d2d2541f5ba59a276f7d0793e340bfa0c7c968d39195fc27b1ccf22",
    "dataset_02.xlsx": "32cfce3dac31fc7189ddc95fc314067625a7987c9be16bfd929712521393f8a9",
}
FILES = list(APPROVED)
START, VALIDATE, LOCK, END = "2019-01", "2022-01", "2024-01", "2024-11"
PROTOCOL_HASH = "28f9d0a6e74ab99e30346162aa4eee4f41c18140bfd9b977a688feab460dc905"
VERSION = "D1.2-validation-v2"
DATE_VERSION = "anchors-v1"
ATOL = 1e-12
CASES = ("T0B", "T0C", "T1C", "T2C", "T3C", "T4C", "T5C", "T6C")
PARTIALS = ("e4", "e15", "e1", "s", "eta", "d", "k")


class VerificationError(ValueError):
    """A mandatory integrity condition failed."""


def require(ok: bool, message: str) -> None:
    if not ok:
        raise VerificationError(message)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprints(root: Path = ROOT, approved: dict = APPROVED) -> dict:
    actual = {f: digest(root / f) for f in approved}
    for f, v in approved.items():
        require(v == actual[f], f"{f} fingerprint {actual[f]} expected {v}")
    require(
        digest(HERE / "evaluation_protocol.md") == PROTOCOL_HASH,
        "Frozen calendar v1 document changed",
    )
    return actual


def number(x: object) -> bool:
    return type(x) in (int, float) and math.isfinite(x)


def role(m: str) -> str:
    if not m:
        return "quarantine"
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m):
        return "invalid"
    if m < START or m > END:
        return "quarantine"
    if m >= LOCK:
        return "reserved"
    if m < VALIDATE:
        return "warmup"
    return m[:4] + ("H1" if m[5:] <= "06" else "H2")


def development(m: str) -> bool:
    return START <= m < LOCK and role(m) != "invalid"


def months() -> list[str]:
    return [
        s
        for y in range(int(START[:4]), int(END[:4]) + 1)
        for i in range(1, 13)
        if START <= (s := date(y, i, 1).strftime("%Y-%m")) <= END
    ]
