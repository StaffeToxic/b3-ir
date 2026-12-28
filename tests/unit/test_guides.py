"""The amounts, fields and rates of the guides on the site come from b3-ir (specs/010)."""

import re
import tomllib
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from b3_ir import foreign_rules, rules
from b3_ir.crypto import load_crypto_year
from b3_ir.domain.crypto import CryptoYear
from b3_ir.domain.crypto_rules import RETURN_CODES, RETURN_GROUP, crypto_amount
from b3_ir.domain.foreign import ForeignYear
from b3_ir.domain.late_payment import late_payment
from b3_ir.domain.models import MonthlyAssessment
from b3_ir.foreign import foreign_report
from b3_ir.inputs import load_inputs
from b3_ir.overview import Overview
from b3_ir.report.foreign_text import INCOME_FIELD, INCOME_PATH, filing_fields
from tests.unit.test_browser_build import build

ROOT = Path(__file__).resolve().parents[2]
GUIDES = {name: re.sub(r"<[^>]+>", "", body) for name, (_, _, body) in build.guide_texts().items()}
TODAY = date(2026, 12, 26)
SELIC = {f"2026-{month:02d}": Decimal(1) for month in range(1, 13)}  # the fine ignores it
ARROW = "\u203a"


def months(tmp_path: Path, *rows: str) -> dict[str, MonthlyAssessment]:
    path = tmp_path / "ops.csv"
    header = "data;tipo;ticker;quantidade;preco;custos;irrf"
    path.write_text("\n".join((header, *rows)), encoding="utf-8")
    result = Overview.build(load_inputs([path]), TODAY)
    assert not result.inputs.unsupported
    return {m.month: m for m in result.year(2026).report.monthly_table}


def tax(tmp_path: Path, month: str, *rows: str) -> Decimal:
    return months(tmp_path, *rows)[month].tax_due


def crypto(tmp_path: Path, *rows: str) -> CryptoYear:
    path = tmp_path / "cripto.csv"
    header = "data;tipo;ativo;quantidade;valor;taxas;local;novo_ativo;nova_quantidade"
    path.write_text("\n".join((header, *rows)), encoding="utf-8")
    result = load_crypto_year(path, 2026, TODAY)
    assert not result.incomplete
    assert not result.unverified
    return result


def foreign(tmp_path: Path, year: int, *rows: str) -> ForeignYear:
    path = tmp_path / "exterior.csv"
    header = (
        "data;tipo;ativo;quantidade;preco;valor;moeda;imposto;pais;cotacao_venda;cotacao_compra"
    )
    path.write_text("\n".join((header, *rows)), encoding="utf-8")
    result = foreign_report([path], year, TODAY)
    assert not any(warning.startswith(rules.UNVERIFIED) for warning in result.warnings)
    return result


@pytest.mark.parametrize(
    ("sold", "cost", "expected"), [(18000, 15000, 0), (20000, 17000, 0), (22000, 19000, 450)]
)
def test_limit_of_20_thousand(tmp_path: Path, sold: int, cost: int, expected: int) -> None:
    rows = (
        f"2026-01-05;compra;ITSA4;1000;{cost // 1000}",
        f"2026-02-10;venda;ITSA4;1000;{sold // 1000}",
    )
    assert tax(tmp_path, "2026-02", *rows) == expected
    line = f"R$ {sold // 1000}.000R$ {cost // 1000}.000R$ 3.000" + (
        f"R$ {expected}" if expected else "Isento"
    )
    assert line in GUIDES["vendi-menos-de-20-mil"]


def test_fund_sale(tmp_path: Path) -> None:
    rows = ("2026-01-05;compra;HGLG11;10;100", "2026-02-10;venda;HGLG11;10;120")
    assert tax(tmp_path, "2026-02", *rows) == 40
    assert "R$ 1.000 e foram vendidas por R$ 1.200 pagam R$ 40" in GUIDES["como-declarar-fii"]


def test_loss_used_later(tmp_path: Path) -> None:
    rows = (
        "2026-02-05;compra;ITSA4;1000;10",
        "2026-03-10;venda;ITSA4;1000;9",
        "2026-04-06;compra;BOVA11;100;100",
        "2026-05-11;venda;BOVA11;100;130",
    )
    assert tax(tmp_path, "2026-05", *rows) == 300
    assert "15% sobre R$ 2.000: R$ 300, e não R$ 450" in GUIDES["prejuizo-na-bolsa"]


def test_average_cost(tmp_path: Path) -> None:
    path = tmp_path / "ops.csv"
    rows = ("2026-01-05;compra;ITSA4;100;10", "2026-01-06;compra;ITSA4;100;14")
    content = ("data;tipo;ticker;quantidade;preco", *rows, "2026-02-10;venda;ITSA4;50;20")
    path.write_text("\n".join(content), encoding="utf-8")
    (asset,) = Overview.build(load_inputs([path]), TODAY).year(2026).report.assets
    assert (asset.quantity, asset.cost) == (150, 1800)
    assert "restam 150 ações com custo de R$ 1.800" in GUIDES["como-declarar-acoes"]


@pytest.mark.parametrize(("days", "fine"), [(10, 33), (60, 198), (61, 200), (90, 200)])
def test_fine(days: int, fine: int) -> None:
    due = date(2026, 6, 30)
    paid = date.fromordinal(due.toordinal() + days)
    assert late_payment(Decimal(1000), due, paid, SELIC).fine == fine


@pytest.mark.parametrize(
    ("sold", "cost", "expected"),
    # 35,000 is the limit itself: exempt. 36,000 - 31,000 = 5,000; 5,000 x 15% = 750.
    [(35000, 30000, 0), (36000, 31000, 750)],
)
def test_crypto_limit(tmp_path: Path, sold: int, cost: int, expected: int) -> None:
    result = crypto(
        tmp_path,
        f"2026-01-05;compra;BTC;0,1;{cost};0;brasil;;",
        f"2026-06-10;venda;BTC;0,1;{sold};0;brasil;;",
    )
    (month,) = result.months
    assert (month.gains, month.tax) == (5000, expected)
    line = f"R$ {sold // 1000}.000R$ {cost // 1000}.000R$ 5.000" + (
        f"R$ {expected}" if expected else "Isento"
    )
    assert line in GUIDES["como-declarar-criptomoedas"]


def test_crypto_swap_and_darf(tmp_path: Path) -> None:
    # 50,000 - 30,000 = 20,000; 20,000 x 15% = 3,000. The ether costs what it was worth: 50,000.
    result = crypto(
        tmp_path,
        "2026-01-05;compra;BTC;0,1;30000;0;brasil;;",
        "2026-06-10;troca;BTC;0,1;50000;0;brasil;ETH;5",
    )
    (month,) = result.months
    assert (month.taxable, month.tax) == (20000, 3000)
    assert month.darf is not None
    assert (month.darf.code, month.darf.due_date) == ("1897", date(2026, 7, 31))
    (ether,) = result.holdings
    assert (ether.asset, ether.total_cost) == ("ETH", 50000)
    text = GUIDES["como-declarar-criptomoedas"]
    assert "O ganho é de R$ 20.000 e o imposto, de R$ 3.000" in text
    assert "O custo do ether passa a ser R$ 50.000" in text
    assert "junho de 2026, por exemplo, vence em 31/07/2026" in text
    assert "O código é 1897 nas vendas a partir de maio de 2026" in text


def test_crypto_loss_is_not_offset(tmp_path: Path) -> None:
    # Bitcoin: 40,000 - 30,000 = 10,000. Ether: 6,000 - 10,000 = -4,000, left out.
    # 10,000 x 15% = 1,500; with the loss it would be 6,000 x 15% = 900.
    result = crypto(
        tmp_path,
        "2026-01-05;compra;BTC;0,1;30000;0;brasil;;",
        "2026-01-05;compra;ETH;1;10000;0;brasil;;",
        "2026-06-10;venda;BTC;0,1;40000;0;brasil;;",
        "2026-06-11;venda;ETH;1;6000;0;brasil;;",
    )
    (month,) = result.months
    assert (month.gains, month.losses, month.tax) == (10000, 4000, 1500)
    text = GUIDES["como-declarar-criptomoedas"]
    assert "15% sobre R$ 10.000: R$ 1.500, e não R$ 900" in text


def test_crypto_codes_of_the_return() -> None:
    codes = [RETURN_CODES[name] for name in ("BTC", "ETH", "SOL", "USDT", "USDC")]
    assert (RETURN_GROUP, codes) == ("08", ["01", "02", "02", "03", "03"])
    assert (
        "grupo 08: código 01 para bitcoin, 02 para outras, como ether e solana, e 03 para "
        "stablecoins, como USDT e USDC"
    ) in GUIDES["como-declarar-criptomoedas"]


def test_futures_count_when_the_position_ends(tmp_path: Path) -> None:
    # 300 - 100 + 900 = 1,100, all in February; 1,100 x 15% = 165.
    found = months(
        tmp_path,
        "2026-01-29;futuro_ajuste;WDOH26;;300;;",
        "2026-01-30;futuro_ajuste;WDOH26;;-100;;",
        "2026-02-03;futuro_encerramento;WDOH26;;900;;",
    )
    assert {name: month.tax_due for name, month in found.items()} == {"2026-02": 165}
    text = GUIDES["imposto-mini-indice-mini-dolar"]
    assert "O lucro é de R$ 1.100, todo em fevereiro. O imposto é de 15%: R$ 165" in text


def test_futures_day_trade(tmp_path: Path) -> None:
    # 1,000 - 400 = 600; 600 x 20% = 120. Withheld: 1,000 x 1% = 10. DARF: 120 - 10 = 110.
    gain = "2026-03-03;futuro_day_trade;WINJ26;;1000;;"
    loss = "2026-03-04;futuro_day_trade;WINJ26;;-400;;"
    assert tax(tmp_path, "2026-03", gain, loss) == 120
    month = months(tmp_path, f"{gain}10", loss)["2026-03"]
    assert month.darf is not None
    assert (month.darf.code, month.darf.amount) == ("6015", 110)
    text = GUIDES["imposto-mini-indice-mini-dolar"]
    assert "20% sobre R$ 600: R$ 120" in text
    assert "retenção de R$ 10 reduz o DARF de R$ 120 para R$ 110" in text


def test_futures_loss_used_with_a_fund(tmp_path: Path) -> None:
    # 100 x (120 - 100) = 2,000; 2,000 - 500 = 1,500; 1,500 x 15% = 225.
    rows = (
        "2026-03-10;futuro_encerramento;WDOJ26;;-500;;",
        "2026-04-06;compra;BOVA11;100;100;;",
        "2026-05-11;venda;BOVA11;100;120;;",
    )
    assert tax(tmp_path, "2026-05", *rows) == 225
    assert "15% sobre R$ 1.500: R$ 225" in GUIDES["imposto-mini-indice-mini-dolar"]


def test_foreign_sale(tmp_path: Path) -> None:
    # 10 x 100 x 5.00 = 5,000; 10 x 120 x 5.50 = 6,600; gain 1,600; 1,600 x 15% = 240.
    result = foreign(
        tmp_path,
        2025,
        "2025-02-10;compra;AAA;10;100;;USD;;;5,00;",
        "2025-08-20;venda;AAA;10;120;;USD;;;5,50;",
    )
    assert [entry.amount_brl for entry in result.entries] == [5000, 6600]
    assert (result.result, result.tax_due) == (1600, 240)
    text = GUIDES["investimentos-no-exterior"]
    assert "US$ 1.000R$ 5,00R$ 5.000" in text
    assert "US$ 1.200R$ 5,50R$ 6.600" in text
    assert "O lucro é de R$ 1.600 e o imposto, de R$ 240" in text


def test_foreign_loss_used_the_next_year(tmp_path: Path) -> None:
    # 2025: 10 x (120 - 200) x 5 = -4,000. 2026: 10 x (300 - 100) x 5 = 10,000.
    # 10,000 - 4,000 = 6,000; 6,000 x 15% = 900.
    result = foreign(
        tmp_path,
        2026,
        "2025-02-10;compra;AAA;10;200;;USD;;;5,00;",
        "2025-08-20;venda;AAA;10;120;;USD;;;5,00;",
        "2026-02-10;compra;BBB;10;100;;USD;;;5,00;",
        "2026-08-20;venda;BBB;10;300;;USD;;;5,00;",
    )
    assert (result.prior_loss, result.result, result.base) == (4000, 10000, 6000)
    assert result.tax_due == 900
    assert "15% sobre R$ 6.000: R$ 900" in GUIDES["investimentos-no-exterior"]


def test_foreign_tax_paid_abroad(tmp_path: Path) -> None:
    # 100 x 5.50 = 550; 550 x 15% = 82.50. Paid there: 30 x 5.40 = 162, deducted up to 82.50.
    result = foreign(
        tmp_path, 2025, "2025-05-15;dividendo;AAA;;;100;USD;30;Estados Unidos;5,50;5,40"
    )
    assert (result.result, result.tax, result.foreign_tax) == (550, Decimal("82.50"), 162)
    assert (result.foreign_tax_credit, result.tax_due) == (Decimal("82.50"), 0)
    text = GUIDES["investimentos-no-exterior"]
    assert "vira R$ 550 e paga R$ 82,50 aqui" in text
    assert "US$ 30, que valem R$ 162 pela cotação de compra de R$ 5,40" in text
    assert "O desconto é de R$ 82,50, e não sobra imposto" in text
    (asset,) = result.assets
    for field in list(filing_fields(asset, 2025))[2:]:
        assert f"“{field}”" in text


def test_every_field_named_is_a_confirmed_one() -> None:
    fields = tomllib.loads((ROOT / "src/b3_ir/data/dirpf/2026.toml").read_text(encoding="utf-8"))
    known = {
        f" {ARROW} ".join(field["caminho"])
        for field in fields["campos"].values()
        if field["status"] == "VERIFIED"
    }
    known.add(f"{INCOME_PATH} > {INCOME_FIELD}".replace(">", ARROW))
    for name, text in GUIDES.items():
        for path in re.findall(rf"(?:Patrimônio|Rendimentos) {ARROW}(?:[^.\n]|\.(?=\d))*", text):
            assert any(path.startswith(field) for field in known), (name, path)


def test_every_guide_links_official_sources() -> None:
    for name, page in build.guide_pages().items():
        assert "__" not in page
        links = re.findall(r'href="(https?://[^"/]+)', page.partition("<h2>Fontes</h2>")[2])
        assert links, name
        # Only B3 can say how its own site works; tax rules need a government source.
        official = "atendimento.b3.com.br" if name.endswith("extratos-b3.html") else ".gov.br"
        assert all(link.endswith(official) for link in links), (name, links)
        assert "<script" not in page


def test_rates_in_the_texts_are_the_current_ones() -> None:
    def text(value: Decimal) -> str:
        return f"{(value * 100).normalize():f}%".replace(".", ",")

    def percent(rule: str) -> str:
        return text(rules.decimal_rule(rule, TODAY)[0])

    assert f"FII e Fiagro: {percent('fii_rate')}" in GUIDES["vendi-menos-de-20-mil"]
    assert f"Day trade: {percent('day_trade_rate')}" in GUIDES["vendi-menos-de-20-mil"]
    assert f"{percent('jcp_withholding_rate')} desde 2026" in GUIDES["dividendos-e-jcp"]
    assert f"retém {percent('dividend_withholding_rate')}" in GUIDES["dividendos-e-jcp"]
    futures = GUIDES["imposto-mini-indice-mini-dolar"]
    rates = f"{percent('day_trade_rate')} em day trade e {percent('stock_swing_rate')} nas outras"
    assert rates in futures
    assert f"Day trade: {percent('irrf_day_trade_rate')} sobre o lucro do dia" in futures
    assert f"Outras operações: {percent('irrf_swing_rate')} sobre a soma" in futures
    assert f"pagam {text(foreign_rules.rate())} uma vez" in GUIDES["investimentos-no-exterior"]
    crypto_rate = text(crypto_amount("crypto_gain_rate", TODAY))
    assert f"paga {crypto_rate} sobre o ganho" in GUIDES["como-declarar-criptomoedas"]


def test_crypto_limits_in_the_text_are_the_current_ones() -> None:
    guide = GUIDES["como-declarar-criptomoedas"]
    assert crypto_amount("crypto_sale_exemption_limit", TODAY) == 35000
    assert "vende até R$ 35 mil em criptomoedas no mês" in guide
    assert crypto_amount("crypto_report_limit", TODAY) == 35000
    assert "mais de R$ 35 mil no mês sem corretora brasileira" in guide
    assert crypto_amount("crypto_report_limit", date(2026, 6, 30)) == 30000
    assert "Até junho de 2026, o limite era de R$ 30 mil" in guide
    assert crypto_amount("crypto_return_minimum", TODAY) == 5000
    assert "custo a partir de R$ 5.000 em cada tipo" in guide
