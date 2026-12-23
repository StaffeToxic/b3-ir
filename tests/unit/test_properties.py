"""Property-based tests for the exact arithmetic (Constitution II).

Sums are compared within a tiny tolerance: Decimal divisions keep 28 significant
digits, so equality is exact in cents but not in the last digit of a repeating decimal.
"""

from datetime import date
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from b3_ir.domain.classify import classify
from b3_ir.domain.costs import allocate_costs
from b3_ir.domain.models import Operation, Side
from b3_ir.domain.positions import build_positions
from b3_ir.money import ZERO
from tests.unit.factories import op

D = date(2026, 3, 2)
TOLERANCE = Decimal("1e-15")

quantities = st.integers(min_value=1, max_value=1_000_000).map(str)
prices = st.decimals(min_value="0.01", max_value="10000", places=2).map(str)
costs = st.decimals(min_value="0", max_value="1000", places=2).map(str)


def trades(side: st.SearchStrategy[Side]) -> st.SearchStrategy[Operation]:
    return st.builds(op, st.just(D), st.just("PETR4"), side, quantities, prices, costs, costs)


def total(operations: list[Operation], side: Side, field: str) -> Decimal:
    return sum((getattr(o, field) for o in operations if o.side is side), ZERO)


@given(st.lists(trades(st.sampled_from(Side)), min_size=1, max_size=8), costs.map(Decimal))
def test_allocated_costs_add_up_to_the_note(ops: list[Operation], note_costs: Decimal) -> None:
    before = sum((o.costs for o in ops), ZERO)
    after = sum((o.costs for o in allocate_costs(ops, note_costs)), ZERO)
    assert abs(after - before - note_costs) <= TOLERANCE


@given(st.lists(trades(st.sampled_from(Side)), min_size=1, max_size=8))
def test_day_trade_split_preserves_every_amount(ops: list[Operation]) -> None:
    classified, _ = classify(ops)
    for side in Side:
        assert total(classified, side, "quantity") == total(ops, side, "quantity")
        for field in ("costs", "irrf"):
            assert abs(total(classified, side, field) - total(ops, side, field)) <= TOLERANCE


@given(st.lists(trades(st.just(Side.BUY)), min_size=1, max_size=6), st.data())
def test_selling_everything_leaves_no_cost(buys: list[Operation], data: st.DataObject) -> None:
    held = int(total(buys, Side.BUY, "quantity"))
    first = data.draw(st.integers(min_value=1, max_value=held))
    sells = [op(date(2026, 3, 3), "PETR4", Side.SELL, str(first), "10")]
    if first < held:
        sells.append(op(date(2026, 3, 4), "PETR4", Side.SELL, str(held - first), "10"))
    classified, _ = classify([*buys, *sells])
    position = build_positions(classified).positions["PETR4"]
    assert position.quantity == ZERO
    assert position.total_cost == ZERO
