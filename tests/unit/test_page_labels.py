"""The page has a name for everything the calculation can send to it."""

import re
from importlib.resources import files

import pytest

from b3_ir.domain.assessment import Category
from b3_ir.domain.models import AssetClass

PAGE = (files("b3_ir.web") / "static" / "index.html").read_text(encoding="utf-8")


def names(constant: str) -> set[str]:
    (body,) = re.findall(rf"const {constant} = \{{([^}}]*)\}}", PAGE)
    return set(re.findall(r"(\w+):", body))


@pytest.mark.parametrize("category", Category)
def test_every_category_has_a_name(category: Category) -> None:
    assert category.value in names("CATEGORY")


@pytest.mark.parametrize("asset_class", AssetClass)
def test_every_class_has_a_name(asset_class: AssetClass) -> None:
    assert asset_class.value in names("CLASS")
