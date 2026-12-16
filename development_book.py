"""Blind the approved Hist Cs_ XML before spreadsheet decoding, including in tests."""

import re
from io import BytesIO
from zipfile import ZipFile

from audit_config import APPROVED, FILES, ROOT, digest, require


def development_book():
    path = ROOT / FILES[0]
    require(digest(path) == APPROVED[FILES[0]], "unrecognized target layout")
    # On this fingerprint only, BK:BV are Jan-Dec 2024. Preserve formula
    # structure and component presence, never decode their numerical payloads.
    pattern = rb'<c (?:t="str" )?r="B[K-V](?:[3-9]|1[0-8]|2[1-8])"[^>]*?(?:/>|>.*?</c>)'

    def mask(match):
        cell = match.group()
        if b"<f" in cell:
            return re.sub(rb"<v[^>]*>[^<]*</v>", b"", cell)
        if re.search(rb"<v[^>]*>[^<]+</v>", cell):
            return re.sub(rb"<v[^>]*>[^<]+</v>", b"<v>WITHHELD</v>", cell).replace(
                b"<c ", b'<c t="str" ', 1
            )
        return cell

    stream = BytesIO()
    with ZipFile(path) as src, ZipFile(stream, "w") as out:
        for name in src.namelist():
            data = src.read(name)
            if name == "xl/worksheets/sheet3.xml":
                data = re.sub(pattern, mask, data)
                cells = re.findall(pattern, data)
                require(
                    len(cells) >= 11 * 24
                    and all(
                        not re.search(rb"<v[^>]*>(?!WITHHELD)[^<]+</v>", c)
                        for c in cells
                    ),
                    "redaction layout drift",
                )
            out.writestr(name, data)
    stream.seek(0)
    return stream
