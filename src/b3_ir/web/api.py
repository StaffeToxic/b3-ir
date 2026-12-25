"""What the page asks for, answered without any network code.

The local server (server.py) and the browser version (browser/) call this same function.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from http import HTTPStatus

from b3_ir.errors import B3IRError
from b3_ir.web.analysis import (
    Uploads,
    analyze_files,
    minimum_tax_files,
    package_files,
    simulate_files,
)

JSON = "application/json"
ZIP = "application/zip"


@dataclass(frozen=True, slots=True)
class Answer:
    status: HTTPStatus
    content: bytes
    content_type: str = JSON


def json_answer(status: HTTPStatus, data: object) -> Answer:
    return Answer(status, json.dumps(data, ensure_ascii=False).encode())


def _decode_uploads(payload: dict[str, object]) -> Uploads:
    items = payload.get("arquivos")
    if not isinstance(items, list):
        raise ValueError("corpo deve ter a lista 'arquivos'")
    if payload.get("aceite_termo") is not True:
        # The disclaimer must be accepted on every use (spec 002, FR-W06).
        raise ValueError("é preciso aceitar o termo de isenção de responsabilidade")
    uploads = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("arquivo inválido")
        name, data = item.get("caminho"), item.get("base64")
        if not isinstance(name, str) or not isinstance(data, str):
            raise ValueError("arquivo sem 'caminho' ou 'base64'")
        try:
            uploads.append((name, base64.b64decode(data, validate=True)))
        except binascii.Error as exc:
            raise ValueError(f"base64 inválido em {name}") from exc
    if not uploads:
        raise ValueError("nenhum arquivo enviado")
    return uploads


def _analyze(payload: dict[str, object], today: date) -> Answer:
    return json_answer(HTTPStatus.OK, analyze_files(_decode_uploads(payload), today))


def _simulate(payload: dict[str, object], today: date) -> Answer:
    result = simulate_files(_decode_uploads(payload), payload.get("cenarios"), today)
    return json_answer(HTTPStatus.OK, result)


def _minimum_tax(payload: dict[str, object], today: date) -> Answer:
    uploads = _decode_uploads(payload)
    result = minimum_tax_files(uploads, payload.get("ano"), payload.get("valores"), today)
    return json_answer(HTTPStatus.OK, result)


def _package(payload: dict[str, object], today: date) -> Answer:
    content = package_files(_decode_uploads(payload), payload.get("ano"), today)
    return Answer(HTTPStatus.OK, content, ZIP)


ROUTES: dict[str, Callable[[dict[str, object], date], Answer]] = {
    "analisar": _analyze,
    "simular": _simulate,
    "minimo": _minimum_tax,
    "pacote": _package,
}


def answer(route: str, body: bytes, today: date) -> Answer:
    """Answer one request; every failure becomes a message for the page."""
    try:
        payload = json.loads(body or b"null")
        if not isinstance(payload, dict):
            raise ValueError("corpo deve ter a lista 'arquivos'")
        return ROUTES[route](payload, today)
    except B3IRError as exc:
        return json_answer(HTTPStatus.UNPROCESSABLE_ENTITY, {"erro": str(exc)})
    except ValueError as exc:  # includes malformed JSON
        return json_answer(HTTPStatus.BAD_REQUEST, {"erro": str(exc)})
    except Exception as exc:  # the page must get an answer, not a dropped connection
        message = (
            f"erro interno do b3-ir ({type(exc).__name__}). Nada foi calculado; "
            "relate o problema sem enviar seus arquivos"
        )
        return json_answer(HTTPStatus.INTERNAL_SERVER_ERROR, {"erro": message})
