"""Local web interface: security properties and parity with the CLI (spec 002)."""

import base64
import io
import json
import threading
import urllib.error
import urllib.request
import zipfile
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Any

import pytest

from b3_ir.errors import B3IRError
from b3_ir.web.analysis import safe_relative_path
from b3_ir.web.server import (
    TOKEN_HEADER,
    load_or_create_token,
    make_server,
    url_of,
)

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "operacoes.csv"


@pytest.fixture
def server() -> Iterator[Any]:
    srv = make_server()
    srv.today = lambda: date(2026, 12, 25)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def base(srv: Any) -> str:
    host, port = srv.server_address[:2]
    return f"http://{host}:{port}"


def post(
    srv: Any, body: object, token: str | None, route: str = "analisar"
) -> tuple[int, dict[str, Any]]:
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers[TOKEN_HEADER] = token
    request = urllib.request.Request(
        base(srv) + f"/api/{route}", json.dumps(body).encode(), headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def example_body() -> dict[str, Any]:
    data = base64.b64encode(EXAMPLE.read_bytes()).decode()
    return {
        "arquivos": [{"caminho": "exemplo/operacoes.csv", "base64": data}],
        "aceite_termo": True,
    }


def test_refuses_non_loopback_host() -> None:
    with pytest.raises(B3IRError, match="próprio computador"):
        make_server(host="0.0.0.0")


def test_page_requires_token(server: Any) -> None:
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(base(server) + "/")
    assert exc.value.code == 403
    with urllib.request.urlopen(url_of(server)) as response:
        page = response.read().decode()
        assert server.token in page
        assert "não é consultoria tributária" in page  # FR-W06
        assert "default-src 'none'" in response.headers["Content-Security-Policy"]


def test_api_requires_token(server: Any) -> None:
    status, body = post(server, example_body(), token=None)
    assert (status, body["erro"]) == (403, "token ausente ou inválido")


def test_api_matches_cli_results(server: Any) -> None:
    status, result = post(server, example_body(), server.token)
    assert status == 200
    assert result["anos"] == [2026]
    may = next(m for m in result["mensal"]["2026"] if m["month"] == "2026-05")
    assert may["darf"]["amount"] == "91.81"
    assert may["darf"]["due_date"] == "2026-06-30"
    itsa = next(p for p in result["anual"]["2026"]["assets"] if p["ticker"] == "ITSA4")
    assert Decimal(itsa["cost"]) == Decimal("573")
    assert [p["ticker"] for p in result["posicoes"]] == ["ITSA4"]


@pytest.mark.parametrize(
    ("body", "message"),
    [
        ({}, "arquivos"),
        ({"arquivos": [], "aceite_termo": True}, "nenhum arquivo"),
        ({"arquivos": [{"caminho": "a.csv", "base64": "%%%"}], "aceite_termo": True}, "base64"),
        ({"arquivos": [{"caminho": "a.csv", "base64": "YQ=="}]}, "aceitar o termo"),
        ({"arquivos": [{"caminho": "a.csv", "base64": "YQ=="}], "aceite_termo": "sim"}, "termo"),
    ],
)
def test_api_rejects_bad_requests(server: Any, body: object, message: str) -> None:
    status, result = post(server, body, server.token)
    assert status == 400
    assert message in result["erro"]


def test_sale_without_purchase_is_reported_and_the_rest_computed(server: Any) -> None:
    csv = (
        "data;tipo;ticker;quantidade;preco\n"
        "2026-01-05;compra;ITSA4;10;9\n2026-01-05;venda;PETR4;10;30\n"
    )
    body = {
        "arquivos": [{"caminho": "x.csv", "base64": base64.b64encode(csv.encode()).decode()}],
        "aceite_termo": True,
    }
    status, result = post(server, body, server.token)
    assert status == 200
    assert "PETR4" in result["nao_suportados"][0]
    assert [p["ticker"] for p in result["posicoes"]] == ["ITSA4"]


@pytest.mark.parametrize(
    ("error", "expected"), [(B3IRError("dado ruim"), 422), (RuntimeError("segredo"), 500)]
)
def test_processing_errors_get_an_answer(
    server: Any, monkeypatch: pytest.MonkeyPatch, error: Exception, expected: int
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise error

    monkeypatch.setattr("b3_ir.web.api.analyze_files", fail)
    body = {"arquivos": [{"caminho": "a.csv", "base64": "YQ=="}], "aceite_termo": True}
    status, result = post(server, body, server.token)
    assert status == expected
    assert "segredo" not in result["erro"]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("nota.pdf", "upload/nota.pdf"),
        ("xp/nota.pdf", "xp/nota.pdf"),
        ("../../etc/passwd", "etc/passwd"),
        ("C:\\Users\\x\\notas\\clear\\n.pdf", "notas/clear/n.pdf"),
        ("a/b/c/d/e.csv", "c/d/e.csv"),
        ("xp/<script>.pdf", "xp/_script_.pdf"),
    ],
)
def test_safe_relative_path(name: str, expected: str) -> None:
    path = safe_relative_path(name)
    assert path == PurePosixPath(expected)
    assert ".." not in path.parts


def test_token_survives_restarts(tmp_path: Path) -> None:
    # A tab opened before a restart must keep working: same token from the same file.
    path = tmp_path / "b3-ir" / "web-token"
    first = load_or_create_token(path)
    assert len(first) >= 32
    assert load_or_create_token(path) == first
    assert make_server(token=first).token == first


def test_corrupt_token_file_is_replaced(tmp_path: Path) -> None:
    path = tmp_path / "web-token"
    path.write_text("curto", encoding="ascii")
    assert load_or_create_token(path) != "curto"


def test_page_asks_for_the_disclaimer_every_time(server: Any) -> None:
    with urllib.request.urlopen(url_of(server)) as response:
        page = response.read().decode()
    assert 'id="aceite"' in page
    assert "Li e aceito o termo de isenção de responsabilidade" in page
    assert 'id="aceite" checked' not in page  # never pre-checked


def test_new_sections_of_the_result(server: Any) -> None:
    _, result = post(server, example_body(), server.token)
    assert result["darfs"][0]["state"] == "vencido"
    assert result["guia"]["2026"]["exercise"] == 2027
    assert len(result["painel"]["2026"]["months"]) == 12
    assert result["conferencia"]["2026"][0]["level"] == "erro"
    assert "<script" not in result["relatorio"]["2026"]


@pytest.mark.parametrize("route", ["simular", "minimo", "pacote"])
def test_every_route_requires_token_and_disclaimer(server: Any, route: str) -> None:
    assert post(server, example_body(), None, route)[0] == 403
    body = {**example_body(), "aceite_termo": False}
    assert post(server, body, server.token, route)[0] == 400


def test_simulation_keeps_the_good_scenario_when_the_other_fails(server: Any) -> None:
    sale = {"ticker": "itsa4", "quantidade": "60", "preco": "12,00"}
    body = {
        **example_body(),
        "cenarios": [
            {"data": "2026-12-28", "vendas": [sale]},
            {"data": "2026-12-28", "vendas": [{**sale, "quantidade": "61"}]},
        ],
    }
    status, result = post(server, body, server.token, "simular")
    assert status == 200
    good, bad = result["cenarios"]
    # 60 x 12 = 720 of sales, within the limit: no tax.
    assert (good["tax_difference"], good["exemption"]["sales_after"]) == ("0", "720.00")
    assert "posição" in bad["erro"]


@pytest.mark.parametrize("scenarios", [None, [], [{}], [{"vendas": "x"}], [1], [{}, {}, {}]])
def test_simulation_rejects_malformed_scenarios(server: Any, scenarios: object) -> None:
    body = {**example_body(), "cenarios": scenarios}
    assert post(server, body, server.token, "simular")[0] == 400


def test_minimum_tax(server: Any) -> None:
    amounts = {"outros_rendimentos": "900.000,00", "imposto_ajuste": "20000"}
    body = {**example_body(), "ano": 2026, "valores": amounts}
    status, result = post(server, body, server.token, "minimo")
    assert status == 200
    # The example has 490 of taxed gains and 3463 of exempt ones; 98 of tax.
    assert Decimal(result["imposto_minimo"]["base"]) == 903953
    # 903953 x (903953 / 60000 - 10)% = 45793.20; less 20098.00.
    assert result["imposto_minimo"]["tax_due"] == "25695.20"
    assert post(server, {**body, "ano": 2025}, server.token, "minimo")[0] == 422
    assert post(server, {**body, "valores": None}, server.token, "minimo")[0] == 400
    bad = {**body, "valores": {"outros_rendimentos": "900.000"}}
    assert "ambíguo" in post(server, bad, server.token, "minimo")[1]["erro"]


def test_package_download(server: Any) -> None:
    request = urllib.request.Request(
        base(server) + "/api/pacote",
        json.dumps({**example_body(), "ano": 2026}).encode(),
        {"Content-Type": "application/json", TOKEN_HEADER: server.token},
        method="POST",
    )
    with urllib.request.urlopen(request) as response:
        assert response.headers["Content-Type"] == "application/zip"
        assert zipfile.is_zipfile(io.BytesIO(response.read()))
    assert post(server, {**example_body(), "ano": "2019"}, server.token, "pacote")[0] == 422
