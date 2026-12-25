"""Bundled names of the fields of the annual return, one file per exercise."""

from __future__ import annotations

import tomllib
from decimal import Decimal
from functools import cache
from importlib.resources import files

from b3_ir.domain.filing_guide import FilingField, FilingMap


@cache
def load_filing_map(exercise: int) -> FilingMap:
    """Map of ``exercise``, or of the closest one when Receita has not published it yet."""
    folder = files("b3_ir.data").joinpath("dirpf")
    known = sorted(int(item.name[:4]) for item in folder.iterdir() if item.name.endswith(".toml"))
    past = [year for year in known if year <= exercise]
    chosen = past[-1] if past else known[0]
    data = tomllib.loads(folder.joinpath(f"{chosen}.toml").read_text(encoding="utf-8"))
    sources = data["fontes"]
    return FilingMap(
        exercise=chosen,
        fields={
            key: FilingField(
                path=tuple(item["caminho"]),
                verified=item["status"] == "VERIFIED",
                source=sources[item["fonte"]],
                checked_on=item["conferido_em"],
                doubt=item.get("motivo", ""),
                minimum=Decimal(item["minimo"]) if "minimo" in item else None,
                minimum_inclusive=item.get("minimo_inclusivo", False),
            )
            for key, item in data["campos"].items()
        },
    )
