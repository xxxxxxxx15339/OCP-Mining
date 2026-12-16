"""Preserve measured cells, including literal zeros, separately from physical hypotheses."""

import re
from contextlib import closing

import numpy as np
import openpyxl
import pandas as pd

from audit_config import HERE, number, require
from day3_mapping import GRADES, UNKNOWN

GATES = (
    "grade_bounds",
    "routing",
    "feed_mass",
    "recovered_mass",
    "moisture_basis",
    "common_units",
    "validated_transform",
    "allocation",
    "operating_inputs",
    "in_domain",
    "intervention_validation",
)


def require_recipe(evidence):
    missing = [k for k in GATES if evidence.get(k) is not True]
    require(not missing, "blocked recipe: " + ",".join(missing))


def mix(values, recovered_mass, *, common_basis=False, verified_masses=False):
    """One conserved component. No feed weights, inferred yields or implicit normalization of concentrations."""
    require(
        common_basis is True and verified_masses is True,
        "unverified concentration or mass",
    )
    x, w = np.asarray(values, dtype=float), np.asarray(recovered_mass, dtype=float)
    require(
        x.shape == w.shape
        and x.ndim == 1
        and np.isfinite(x).all()
        and (x >= 0).all()
        and np.isfinite(w).all()
        and (w >= 0).all()
        and 0 < w.sum() < np.inf,
        "invalid mixture",
    )
    return float(x @ (w / w.sum()))


def sensitivity(x, k, sign, *, hypothesis=None, production=False):
    require(production is False, "no verified plant transformation")
    require(number(x) and number(k) and sign in ("+", "-"), "invalid scenario")
    d = k if sign == "+" else -k
    if hypothesis == "additive":
        return x + d
    if hypothesis == "relative":
        return x * (1 + d)
    raise ValueError("explicit sensitivity hypothesis required")


def value(cell, cached):
    if cell.data_type != "f":
        require(cell.value is None or number(cell.value), "non-numeric cell")
        return cell.value
    match = re.fullmatch(r"=(\d+)/2\.1852", cell.value)
    require(match is not None, "unsupported grade formula")
    v = int(match[1]) / 2.1852
    require(number(cached) and abs(v - cached) < 1e-12, "grade cache mismatch")
    return v


def inventory(out):
    grades, plants, issues = [], [], []
    with (
        closing(openpyxl.load_workbook(HERE / GRADES)) as book,
        closing(openpyxl.load_workbook(HERE / GRADES, data_only=True)) as cache,
    ):
        require(book.sheetnames == ["Feuil1"], "unexpected plant sheet")
        s = book.active
        require(
            [s.cell(1, i).value for i in [6, 8, 10]]
            == ["Laverie BA", "Laverie Daoui", "Laverie MEA"],
            "plant names",
        )
        require(
            [c.value for c in s[2][2:]]
            == ["Min", "Max", "Evolution"] + ["LS", "LF"] * 3,
            "plant headers",
        )
        for i, row in enumerate(s.iter_rows(min_row=3), 3):
            grade, label, lo, hi, sign = row[:5]
            if grade.value:
                group = grade.value.strip()
                source = grade.coordinate
            name = label.value
            unit = "%" if "%" in name else "ppm" if "ppm" in name.lower() else UNKNOWN
            low, high = [value(c, cache.active[c.coordinate].value) for c in [lo, hi]]
            flags = []
            if low is None or high is None:
                flags.append("missing bound")
            elif low > high:
                flags.append("reversed bounds")
            elif low == high:
                flags.append("zero width")
            if unit == UNKNOWN:
                flags.append("unit not labelled")
            if name == "Ni PPM" and group == "HTN - HTM":
                flags.append("Ni scale outlier, verify row and unit")
            common = {
                "workbook": GRADES,
                "sheet": s.title,
                "grade": group,
                "grade_cell": source,
                "variable": name,
                "label_cell": label.coordinate,
                "unit": unit,
                "basis": UNKNOWN,
            }
            cells = f"{lo.coordinate}:{hi.coordinate}"
            grades.append(
                {
                    **common,
                    "minimum": low,
                    "maximum": high,
                    "nominal": None,
                    "nominal_status": "UNAVAILABLE",
                    "source_cells": cells,
                    "min_formula": lo.value if lo.data_type == "f" else None,
                    "max_formula": hi.value if hi.data_type == "f" else None,
                    "min_format": lo.number_format,
                    "max_format": hi.number_format,
                    "missing_min": low is None,
                    "missing_max": high is None,
                    "flags": " | ".join(flags),
                }
            )
            issues.extend([{**common, "cells": cells, "issue": flag} for flag in flags])
            require(sign.value in ["+", "-"], "unknown evolution sign")
            for col in (6, 8, 10):
                rec = {
                    **common,
                    "plant": s.cell(1, col).value,
                    "direction": sign.value,
                    "direction_cell": sign.coordinate,
                    "coefficient_unit": UNKNOWN,
                    "valid_input_range": UNKNOWN,
                    "semantics": UNKNOWN,
                    "routing": UNKNOWN,
                    "production_eligible": False,
                }
                for k, c in zip(["LS", "LF"], row[col - 1 : col + 1], strict=True):
                    rec[k] = value(c, cache.active[c.coordinate].value)
                    rec[k + "_missing"] = rec[k] is None
                    rec[k + "_cell"] = c.coordinate
                    rec[k + "_format"] = c.number_format
                    rec[k + "_formula"] = c.value if c.data_type == "f" else None
                    if rec[k] is None:
                        issues.append(
                            {
                                **common,
                                "cells": c.coordinate,
                                "issue": "missing coefficient",
                            }
                        )
                plants.append(rec)
    g = pd.DataFrame(grades)
    require(
        len(g) == 102
        and g.grade.nunique() == 6
        and not g.duplicated(["grade", "variable"]).any(),
        "grade inventory",
    )
    g.to_csv(out / "mining_grades.csv", index=False)
    p = pd.DataFrame(plants)
    p.to_csv(out / "washing_plant_transformations.csv", index=False)
    pd.DataFrame(issues).to_csv(out / "material_data_quality.csv", index=False)
    eligibility = p[["grade", "variable", "plant"]].assign(
        descriptive=True,
        sensitivity_only=p.LS.notna() & p.LF.notna(),
        verified_mixing=False,
        verified_recipe=False,
        blockers=",".join(GATES),
    )
    eligibility.to_csv(out / "mixing_eligibility.csv", index=False)
    return g
