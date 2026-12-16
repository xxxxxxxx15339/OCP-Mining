"""Workbook evidence is stronger than any proposed join to a hashed header."""

import re
from contextlib import closing

import numpy as np
import openpyxl
import pandas as pd
from openpyxl.utils import get_column_letter

from audit_config import FILES, HERE, number, require
from day2_features import C, P
from mapping_registry import PROXIES

MAP = "Real_mapping_data_hackathon.xlsx"
GRADES = "Classeur6.xlsx"
ALT = "cs_prediction.zip"
D2 = HERE / "day2-d6f10e0cf6bd432bb1508d709f613059"
D1 = HERE / "day1-f4f91aa50068453eb3ff92f43ca66711"
UNKNOWN = "UNKNOWN"
AXES = ["Axe_01", "Axe_02_client01", "Axe_02_Client02", "Axe_02_Client03"]
# Independent expected sequences protect against reordered worksheets.
SEQUENCES = [
    "Al2O3 As CaO Cd CO2 Cr Density Fluoride Fe2O3 K2O MgO Na2O Ni P2O5 Pb Si_reactive Si_total Rock_SO4 sup_10 sup_125 sup_160 sup_250 sup_315 sup_40 sup_400 sup_500 sup_80 TS",
    "P2O5 CaO Ca_P H2O CO2 MO Si_total MgO Al2O3 Fe2O3 Cd Cd_per_P Fluoride Si_reactive",
    "P2O5 CaO H2O CO2 MO Si_total MgO Al2O3 Fe2O3 Cd Fluoride Si_reactive Ca_P Cd_per_P",
    "P2O5 CaO Ca_P H2O Si_total Si_reactive MgO Fe2O3 Al2O3 K2O Na2O SO3 CO2 MO Fluoride Cl Cd Cd_per_P Ba Sr",
]
TAGS = [
    "P2O5",
    "Cd",
    "MgO",
    "CaO",
    "Si",
    "Al2O3",
    "Fe2O3",
    "CO2",
    "Fluoride",
    "H2O",
    "MO",
    "K2O",
    "Na2O",
    "SO3",
    "Rock_SO4",
    "As",
    "Cr",
    "Ni",
    "Pb",
]
SIEVES = [10, 40, 80, 125, 160, 250, 315, 400, 500]
FORMULAS = {
    "Rock_SO4": "SO4",
    "Si_reactive": "SiO2",
    "Si_total": "SiO2",
    "Fluoride": "F-",
    "Cl": "Cl-",
}
NAMES = {
    "Al2O3": "aluminium oxide",
    "As": "arsenic",
    "CaO": "calcium oxide",
    "Cd": "cadmium",
    "CO2": "carbon dioxide",
    "Cr": "chromium",
    "Density": "density (medium unspecified)",
    "Fluoride": "fluoride",
    "Fe2O3": "iron(III) oxide",
    "K2O": "potassium oxide",
    "MgO": "magnesium oxide",
    "Na2O": "sodium oxide",
    "Ni": "nickel",
    "P2O5": "phosphorus pentoxide equivalent",
    "Pb": "lead",
    "Si_reactive": "reactive silica",
    "Si_total": "total silica",
    "Rock_SO4": "rock sulfate",
    "H2O": "water",
    "SO3": "sulfur trioxide",
    "Ba": "barium",
    "Sr": "strontium",
    "Cl": "chloride",
    "Ca_P": "CaO divided by P2O5",
    "Cd_per_P": "cadmium per kg P2O5",
}


def identify(label, header, axis):
    if header == "Densité g/l":
        return "Density", "density", "g/L"
    if header == "Element 4 / Element 1":
        return "Ca_P", "E4/E1", "ratio"
    if header == "Element 2 (mg/kg Element 1)":
        return "Cd_per_P", "E2_per_E1", "mg/kg P2O5"
    match = re.fullmatch(r"Element (\d+)(?: \((total|réactif)\))? \((%|ppm)\)", header)
    require(bool(match), f"unrecognized mapping {header}")
    i = int(match[1])
    if i == 5:
        name = {"total": "Si_total", "réactif": "Si_reactive"}[match[2]]
    elif i <= 19:
        name = TAGS[i - 1]
    elif axis == "Axe01":
        name = "sup_" + label.split("_")[1].removesuffix("µm") if i != 30 else "TS"
    else:
        name = {20: "Cl", 21: "Ba", 22: "Sr"}[i]
    return name, f"E{i}", match[3]


def validate_registry(reg):
    keys = ["axis", "client", "chemical_identifier", "canonical_name"]
    require(
        not reg.duplicated(keys[:-2] + ["source_column"]).any(),
        "duplicate source column",
    )
    require(not reg.duplicated(keys).any(), "duplicate chemical identifier")
    for key, g in reg.groupby(keys[:-1]):
        require(
            len(g) == 1
            or (
                key[-1] == "E5" and set(g.canonical_name) == {"Si_total", "Si_reactive"}
            ),
            "duplicate chemical identifier",
        )
    require(
        reg.groupby(["axis", "original_header"]).canonical_name.nunique().max() == 1,
        "inconsistent header within axis",
    )
    require(
        reg.groupby(["axis", "canonical_name"]).original_header.nunique().max() == 1,
        "inconsistent header by client",
    )


def registry(out):
    refs = pd.read_csv(D2 / "feature_inventory.csv").set_index("excel")
    records = []
    with closing(openpyxl.load_workbook(HERE / MAP)) as mapping:
        require(mapping.sheetnames == AXES, "review mapping worksheet changes")
        for idx, s in enumerate(mapping):
            axis = "Axe02" if idx else "Axe01"
            client = f"Client{idx:02}" if idx else "shared"
            file = FILES[1 if idx else 2]
            sheet = f"Sheet_{idx or 2:02}"
            start = [2, 5, 3, 3][idx]
            with closing(openpyxl.load_workbook(HERE / file, read_only=True)) as w:
                headers = next(w[sheet].values)[start - 1 :]
            for i, ((label, h), header, expected) in enumerate(
                zip(s.values, headers, SEQUENCES[idx].split(), strict=True), 1
            ):
                name, identifier, unit = identify(label, h, axis)
                require(name == expected, "unexpected order")
                col = get_column_letter(start + i - 1)
                if not idx:
                    require(refs.loc[col, "column"] == header, "Day 2 header drift")
                anchored = not idx and col in ("D", "O", "S")
                if anchored:
                    require(
                        PROXIES[identifier.lower()][:2] == (col, header),
                        "core crosswalk",
                    )
                formula = FORMULAS.get(
                    name,
                    name
                    if name in NAMES and name not in ("Density", "Ca_P", "Cd_per_P")
                    else "",
                )
                records.append(
                    {
                        "axis": axis,
                        "client": client,
                        "source_workbook": file,
                        "source_sheet": sheet,
                        "source_column": col,
                        "original_header": header,
                        "day2_name": refs.loc[col, "feature_name"] if not idx else "",
                        "mapping_workbook": MAP,
                        "mapping_sheet": s.title,
                        "mapping_cells": f"A{i}:B{i}",
                        "original_label": label,
                        "element_header": h,
                        "chemical_identifier": identifier,
                        "canonical_name": name,
                        "chemical_name": NAMES.get(name, label),
                        "chemical_formula": formula,
                        "original_unit": UNKNOWN,
                        "mapping_unit": unit,
                        "canonical_unit": "raw worksheet scale",
                        "measurement_basis": UNKNOWN,
                        "conversion_formula": "identity (no conversion)",
                        "valid_range": UNKNOWN,
                        "mapping_evidence": "official A:B pair, historical positional join"
                        + (" + project lead identity" if anchored else ""),
                        "official_pair_status": "VERIFIED",
                        "confidence_status": "VERIFIED" if anchored else "PROVISIONAL",
                        "scale_status": "CONFLICTING" if name == "P2O5" else UNKNOWN,
                        "timestamp": "record_day",
                        "availability_timestamp": UNKNOWN,
                        "recipe_computability": "UNAVAILABLE",
                        "prediction_eligibility": "conditional proxy"
                        if not idx
                        else "UNAVAILABLE",
                    }
                )
    reg = pd.DataFrame(records)
    validate_registry(reg)
    reg["matching_header_scopes"] = reg.groupby(
        ["original_header", "canonical_name"]
    ).source_sheet.transform("size")
    require(
        reg.groupby("original_header").canonical_name.nunique().max() == 1,
        "contradictory positional joins",
    )
    conflicts = []
    for i, g in reg.groupby("chemical_identifier"):
        if g.axis.nunique() > 1 and g.canonical_name.nunique() > 1 and i != "E5":
            conflicts.append(
                [
                    i,
                    "CONFLICTING",
                    ",".join((g.axis + " " + g.canonical_name).unique()),
                    "scope by axis",
                ]
            )
    conflicts.extend(
        [
            ["E5", "PROVISIONAL", "reactive and total", "retain both qualifiers"],
            ["E1", "CONFLICTING", "historical scale vs examples", "no conversion"],
            ["E11", "UNAVAILABLE", "MO only on Axe02", "do not add to Axe01"],
            [
                "density",
                "UNKNOWN",
                "medium unspecified",
                "do not use for reactor density",
            ],
            [
                "E20-E29",
                "UNKNOWN",
                "sup convention not defined",
                "block derived fractions",
            ],
            ["E30", "UNKNOWN", "TS not expanded", "flag above 100"],
            [
                "hashed headers",
                "PROVISIONAL",
                "no literal historical headers in official mapping",
                "retain original aliases",
            ],
        ]
    )
    pd.DataFrame(conflicts, columns=["identifier", "status", "issue", "action"]).to_csv(
        out / "mapping_conflicts.csv", index=False
    )
    reg.to_csv(out / "chemical_mapping_registry.csv", index=False)
    return reg[reg.axis == "Axe01"].set_index("day2_name")


def divide(num, den):
    return (num / den.where(np.isfinite(den) & (den > 0))).replace(
        [np.inf, -np.inf], np.nan
    )


def stored_ratios():
    dates = pd.read_csv(HERE / "date_resolution_audit.csv", dtype={"sheet": str})
    rows = []
    for f, limit in [(1, 3), (2, 1)]:
        with closing(
            openpyxl.load_workbook(HERE / FILES[f], read_only=True, data_only=True)
        ) as w:
            for i, s in enumerate(w.worksheets[:limit], 1):
                ok = dates[
                    (dates.sheet == f"{f}.{i}")
                    & dates.development
                    & dates.strict.notna()
                ]
                ids = set(ok.row)
                it = iter(s.values)
                headers = next(it)
                x = pd.DataFrame(
                    [r for j, r in enumerate(it, 2) if j in ids], columns=headers
                )

                def values(code, x=x):
                    return (
                        x["feature_" + code]
                        .map(lambda v: float(v) if number(v) else np.nan)
                        .astype(float)
                    )

                p = values("9160cc088e5c")
                for name, base, stored in [
                    ("CaO/P", values("06ba777180c7"), values("d49b0a809ac1")),
                    ("Cd/P x100", 100 * values("a2ac6aa6c058"), values("c498f0e8864e")),
                ]:
                    for scale, factor in [("raw", 1), ("BPL hypothesis", 2.1852)]:
                        errors = (divide(base, p / factor) - stored).dropna().abs()
                        rows.append(
                            [
                                FILES[f],
                                s.title,
                                name,
                                scale,
                                len(errors),
                                (errors < 1e-9).sum(),
                                errors.median(),
                                errors.max(),
                            ]
                        )
    return pd.DataFrame(
        rows,
        columns=[
            "file",
            "sheet",
            "ratio",
            "denominator",
            "n",
            "within_1e-9",
            "median_absolute_error",
            "max_absolute_error",
        ],
    )


def scales(out, reg, assays):
    strict = assays["strict"]
    checks = []
    for policy, x in assays.items():
        for k in x:
            if reg.loc[k, "mapping_unit"] == "%":
                ok = x[k].dropna()
                checks.append(
                    [
                        policy,
                        k,
                        "outside nominal 0-100",
                        len(ok),
                        int((~ok.between(0, 100)).sum()),
                    ]
                )
        silica = x[["anon_Q", "anon_R"]].dropna()
        checks.append(
            [
                policy,
                "Q and R",
                "reactive above total",
                len(silica),
                int((silica.anon_Q > silica.anon_R).sum()),
            ]
        )
    pd.DataFrame(
        checks, columns=["policy", "alias", "review_flag", "support", "count"]
    ).to_csv(out / "chemical_quality.csv", index=False)
    stats = strict.agg(["count", "min", "mean", "max"]).T
    reg.join(stats).to_csv(out / "chemical_feature_dictionary.csv")
    stored_ratios().to_csv(out / "stored_ratio_checks.csv", index=False)
    pd.DataFrame(
        [
            [
                "Classeur6 C:D rows 3,20,37,54",
                "numerator (unit unspecified)",
                "P2O5 label",
                "x / 2.1852",
                "VERIFIED",
                "formula only",
            ],
            ["Sheet_02 O", "raw", "raw", "x", "VERIFIED", "model input"],
            [
                "Sheet_02 O",
                "assumed BPL",
                "hypothetical P2O5",
                "x / 2.1852",
                "PROVISIONAL",
                "diagnostics only",
            ],
        ],
        columns=["scope", "source", "output", "formula", "status", "use"],
    ).to_csv(out / "unit_conversion_registry.csv", index=False)
    checks = []
    for policy, x in assays.items():
        g = x[[P, C]].copy()
        g["P_if_BPL"] = g[P] / 2.1852
        g["Ca_P_raw"] = divide(g[C], g[P])
        g["Ca_P_if_BPL"] = divide(g[C], g.P_if_BPL)
        g["oxide_sum_raw"] = g[P] + g[C]
        g["oxide_sum_if_BPL"] = g.P_if_BPL + g[C]
        g.describe().T.assign(above100=(g > 100).sum()).to_csv(
            out / f"{policy}_scale_summary.csv"
        )
        g.to_csv(out / f"{policy}_scale_hypotheses.csv")
        sieve = x[
            [reg.index[reg.canonical_name == f"sup_{i}"].item() for i in SIEVES]
        ].dropna()
        for label, mask in [
            ("all in [0,100]", sieve.ge(0).all(axis=1) & sieve.le(100).all(axis=1)),
            ("nonincreasing", np.all(np.diff(sieve, axis=1) <= 0, axis=1)),
            ("nondecreasing", np.all(np.diff(sieve, axis=1) >= 0, axis=1)),
            ("sum <= 100", sieve.sum(axis=1) <= 100),
        ]:
            checks.append([policy, label, len(mask), int(mask.sum())])
    pd.DataFrame(
        checks, columns=["policy", "complete_sieve_test", "n", "satisfied"]
    ).to_csv(out / "granulometry_checks.csv", index=False)
