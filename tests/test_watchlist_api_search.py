"""POST /v1/watchlist/search devuelve la nota de identificador igual que las alertas (SOL325, prod 28 dic 2026)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Al final, como el pythonpath de pytest: cdk/lambdas trae cryptography de Linux y no debe tapar la local.
for _p in (ROOT / "cdk" / "lambdas", ROOT / "tests"):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))

import handler_watchlist_api as api  # noqa: E402
import watchlist_index as wi  # noqa: E402
from test_watchlist_index import IDX  # noqa: E402


def _search(name, party_type, curp=None):
    subject = wi.Subject("search", name, party_type, wi.subject_ids(None, curp, None), [])
    return [api.match_to_api(m) for m in IDX.match(subject)]


def test_search_returns_identifier_note_on_review():
    # Prueba de prod de SOL325 (a): la CURP coincide salvo los últimos caracteres.
    [m] = _search("Liliana Cisneros Tapia", "individual", curp="CITL801109MMNSPL99")
    assert (m["extId"], m["matchedBy"], m["severity"]) == ("58021", "id_review", "medium")
    assert m["identifierNote"].startswith("Por revisar: la CURP coincide salvo los últimos caracteres.")


def test_search_without_note_has_no_field():
    # Por nombre y sin identificadores no hay nota: el campo no aparece (respuesta igual que antes).
    [m] = _search("Green Agropacific", "organization")
    assert m["matchedBy"] == "name"
    assert "identifierNote" not in m
