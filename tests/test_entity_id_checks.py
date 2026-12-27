"""Avisos de identificadores al guardar una entidad y «Otro identificador» con código del catálogo (paso 5B).

Los avisos nunca rechazan ni cambian lo guardado. Números de personas sintéticos; RFC de empresas públicos.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cdk" / "lambdas"))

import entity_id_checks as chk  # noqa: E402
import nuwa_entities_pg as ents  # noqa: E402
import nuwa_ids  # noqa: E402
import watchlist_names as wn  # noqa: E402


def warn(**fields):
    return chk.identifier_warnings(fields)


def test_rfc_y_curp_correctos_no_avisan():
    assert warn(party_type="individual", name="Juan Pérez García", rfc="PEGJ800101AB6", curp="PEGJ800101HDFRRN03") == []
    assert warn(party_type="organization", name="Grupo Bimbo, S.A.B. de C.V.", rfc="GBI810615RI8") == []
    assert warn(party_type="individual", name="Juan Pérez") == []


def test_rfc_de_empresa_en_persona_y_al_reves():
    w = warn(party_type="individual", name="Juan Pérez García", rfc="GBI810615RI8")
    assert [(x["field"], x["code"]) for x in w] == [("rfc", "MX_RFC_PM")]
    assert "persona moral" in w[0]["message"]
    w = warn(party_type="organization", name="Grupo Bimbo", rfc="PEGJ800101AB6")
    assert "persona física" in w[0]["message"]


def test_curp_en_empresa_y_verificador_incorrecto():
    w = warn(party_type="organization", name="Grupo Bimbo", curp="PEGJ800101HDFRRN03")
    assert w[0]["field"] == "curp" and "Una empresa no tiene CURP" in w[0]["message"]
    w = warn(party_type="individual", name="Juan Pérez García", curp="PEGJ800101HDFRRN04")
    assert w == [{"field": "curp", "code": "MX_CURP", "value": "PEGJ800101HDFRRN04",
                  "message": "CURP: El dígito verificador no corresponde."}]


def test_iniciales_que_no_corresponden_al_nombre_solo_avisan():
    w = warn(party_type="individual", name="Ana López Ruiz", rfc="PEGJ800101AB6")
    assert len(w) == 1 and "no descarta la identidad" in w[0]["message"]
    w = warn(party_type="organization", name="Cementos Mexicanos", rfc="GBI810615RI8")
    assert "se esperaba CME" in w[0]["message"]


def test_otro_identificador_con_codigo_del_catalogo():
    assert chk.other_id_code("co_nit") == "CO_NIT"
    assert chk.other_id_code("MX_CURP") is None, "México tiene sus campos"
    assert chk.other_id_code("MRZ_TD3") is None
    assert chk.other_id_code("XX_NADA") is None
    w = warn(party_type="individual", name="X", other_ids=[
        {"type": "tax_id", "value": "9001234567", "code": "CO_NIT"},
        {"type": "tax_id", "value": "12345678000195", "code": "BR_CNPJ"},
        {"type": "cedula", "value": "79876543"},
    ])
    assert [x["code"] for x in w] == ["CO_NIT", "BR_CNPJ"]
    assert w[0]["message"] == "NIT (Colombia): El dígito verificador no corresponde."
    assert "de empresa" in w[1]["message"]


def test_cada_codigo_del_catalogo_tiene_tipo_para_el_cruce_de_listas():
    for e in nuwa_ids.catalog()["identificadores"]:
        assert e.get("tipoLista") in chk.OTHER_ID_TYPES + ("rfc", "curp"), e["code"]
    assert chk.list_type_for_code("CO_CC") == "cedula"
    assert chk.list_type_for_code("PE_DNI") == "national_id"
    assert chk.list_type_for_code("VE_RIF") == "tax_id"
    assert chk.list_type_for_code("US_SSN") == "ssn"
    assert chk.list_type_for_code("LEI") == "other"


def test_normalize_other_ids_guarda_el_codigo_y_toma_el_tipo_del_catalogo():
    out = ents.normalize_other_ids([
        {"type": "other", "value": "900.123.456-7", "code": "co_nit"},
        {"type": "passport", "value": "G1234567"},
        {"type": "cedula", "value": "PEGJ800101HDFRRN03", "code": "MX_CURP"},  # código no aceptado: se ignora
    ])
    assert out == [
        {"type": "tax_id", "value": "9001234567", "code": "CO_NIT"},
        {"type": "passport", "value": "G1234567"},
        {"type": "cedula", "value": "PEGJ800101HDFRRN03"},
    ]
    assert ents.normalize_other_ids([{"type": "ssn", "value": "123-45-6789"}]) == [{"type": "ssn", "value": "123456789"}]


def test_el_cruce_de_listas_usa_el_tipo_del_catalogo():
    subject = wn.IdSet.build(other=[(o["type"], o["value"]) for o in ents.normalize_other_ids(
        [{"value": "79.876.543", "code": "CO_CC"}])])
    record = wn.IdSet.build(other=[("cedula", "79876543")])
    assert wn.compare_ids(subject, record).confirmed_by == "cedula"


def test_aviso_nunca_impide_guardar(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(chk.nuwa_ids, "validate_id", boom)
    assert warn(party_type="individual", name="Juan", rfc="PEGJ800101AB6",
                other_ids=[{"type": "tax_id", "value": "9001234567", "code": "CO_NIT"}]) == []
