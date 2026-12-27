"""Pruebas de nuwa_ids (port a Python de lib/ids del BFF, biblioteca nuwa-ids de Diego).

1. Las pruebas unitarias de Diego, portadas tal cual.
2. Diferenciales contra python-stdnum: 5,443 casos (tests/fixtures/ids-fixtures.json, mismos que el BFF).
3. Golden: salida completa de la versión TypeScript del BFF en ~9,600 casos (scripts/ids/gen_golden.mts).
Los números de personas son sintéticos; los RFC de empresas son públicos.
"""

from __future__ import annotations

import gzip
import json
import os
from collections import defaultdict

import pytest

import nuwa_ids as ids
from nuwa_ids import _util
from nuwa_ids._util import gs1_check_digit, icao_check_digit

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


# ───────────────────────── 1. Pruebas unitarias de Diego ─────────────────────────

def test_cobertura_30_paises_mas_internacionales():
    countries = {d.country for d in ids.DEFINITIONS}
    assert len(countries) == 31
    assert "INT" in countries
    assert len(ids.DEFINITIONS) == 71


def test_rfc_reales_de_empresas():
    for rfc, y, m, d in [("GBI810615RI8", 81, 6, 15), ("CEM880726UZA", 88, 7, 26), ("TME840315KT6", 84, 3, 15)]:
        r = ids.validate_id("MX_RFC_PM", rfc)
        assert r["validation"]["ok"] is True
        assert r["validation"]["checksumOk"] is True
        date = r["decoded"]["date"]
        assert [date["yy"], date["month"], date["day"]] == [y, m, d]


def test_clave_de_razon_social():
    assert "GBI" in ids.rfc_company_keys("Grupo Bimbo, S.A.B. de C.V.")
    assert "CEM" in ids.rfc_company_keys("CEMEX, S.A.B. de C.V.")
    assert "TME" in ids.rfc_company_keys("Teléfonos de México, S.A.B. de C.V.")


def test_clave_de_nombre_de_persona_rfc_y_curp():
    p = ids.split_full_name("Juan Pérez García")[0]
    assert ids.rfc_person_keys(p) == ["PEGJ"]
    assert ids.curp_keys(p) == [{"key": "PEGJ", "consonants": "RRN"}]
    q = ids.split_full_name("María de la Luz Hernández de la Cruz")[0]
    assert q["paterno"] == "HERNANDEZ"
    assert q["materno"] == "DE LA CRUZ"
    assert "HECL" in ids.rfc_person_keys(q)
    assert ids.curp_keys(q)[0] == {"key": "HECL", "consonants": "RRZ"}
    s = {"nombres": "Ana", "paterno": "Smith", "orden": ""}
    assert ids.rfc_person_keys(s) == ["SMAN"]
    assert ids.curp_keys(s)[0]["key"] == "SIXA"
    assert ids.rfc_person_keys({"nombres": "Ofelia", "paterno": "Pueblo", "materno": "Torres", "orden": ""}) == ["PUTX"]


def test_curp_decodifica_fecha_sexo_y_entidad():
    r = ids.validate_id("MX_CURP", "PEGJ800101HDFRRN03")
    assert r["validation"]["ok"] is True
    assert r["decoded"]["sex"] == "M"
    assert r["decoded"]["place"] == "Ciudad de México"
    assert r["decoded"]["date"]["year"] == 1980
    assert ids.validate_id("MX_CURP", "PEGJ800101HDFRRN04")["validation"]["ok"] is False


def test_mrz_especimenes_oaci():
    td3 = ids.validate_id("MRZ_TD3", "P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<\n"
                                     "L898902C36UTO7408122F1204159ZE184226B<<<<<10")
    assert td3["validation"]["ok"] is True
    assert td3["decoded"]["extra"]["apellidos"] == "ERIKSSON"
    assert td3["decoded"]["extra"]["nombres"] == "ANNA MARIA"
    assert td3["decoded"]["sex"] == "F"
    td1 = ids.validate_id("MRZ_TD1", "I<UTOD231458907<<<<<<<<<<<<<<<\n7408122F1204159UTO<<<<<<<<<<<6\n"
                                     "ERIKSSON<<ANNA<MARIA<<<<<<<<<<")
    assert td1["validation"]["ok"] is True
    assert icao_check_digit("L898902C3") == "6"


def test_verificadores_documentados():
    assert ids.validate_id("UY_CI", "1.234.567-2")["validation"]["checksumOk"] is True
    assert ids.validate_id("UY_CI", "1.234.567-3")["validation"]["checksumOk"] is False
    assert ids.validate_id("UY_CI", "1.234.567-3")["validation"]["ok"] is True, "no estricto: solo avisa"
    assert gs1_check_digit("400638133393") == "1"


def test_identificadores_sin_verificador():
    assert ids.validate_id("US_SSN", "666-12-3456")["validation"]["ok"] is False
    assert ids.validate_id("US_SSN", "123-00-4567")["validation"]["ok"] is False
    assert ids.validate_id("US_SSN", "078-05-1120")["validation"]["ok"] is False
    assert ids.validate_id("US_EIN", "07-1234567")["validation"]["ok"] is False
    assert ids.validate_id("GB_NINO", "AB 12 34 56 C")["validation"]["ok"] is True
    assert ids.validate_id("GB_NINO", "GB123456A")["validation"]["ok"] is False
    assert ids.validate_id("PA_CEDULA", "8-123-4567")["validation"]["ok"] is True
    assert ids.validate_id("PA_CEDULA", "PE-12-345")["decoded"]["place"] == "Panameño nacido en el extranjero"
    assert ids.validate_id("BO_CI", "1234567 LP")["decoded"]["place"] == "Expedido en La Paz"
    assert ids.validate_id("HN_DNI", "0801-1985-01234")["decoded"]["place"] == "Francisco Morazán (municipio 01)"


def test_identificadores_con_datos_embebidos():
    cuit = ids.validate_id("AR_CUIT", "20-12345678-6")
    assert cuit["validation"]["ok"] is True
    assert cuit["decoded"]["sex"] == "M"
    assert cuit["decoded"]["embedded"] == [{"code": "AR_DNI", "value": "12345678"}]
    pan = ids.validate_id("IN_PAN", "ABCPK1234F")
    assert pan["decoded"]["entity"] == "persona"
    assert pan["decoded"]["nameKey"] == "K"


def test_find_identifiers_genericos_exigen_palabra_clave():
    assert ids.find_identifiers("Pedido número 123456789 entregado.") == []
    con = ids.find_identifiers("Employer Identification Number (EIN): 12-3456789", countries=["US"])
    assert con[0]["code"] == "US_EIN"
    assert con[0].get("keyword"), "debe registrar la palabra clave encontrada"


def test_find_identifiers_varios_ids_en_una_nota():
    t = ("Juan Pérez García, CURP PEGJ800101HDFRRN03, accionista de Grupo Bimbo (RFC GBI810615RI8). "
         "En Argentina figura con CUIT 20-12345678-6.")
    found = ids.find_identifiers(t)
    assert [m["code"] for m in found] == ["MX_CURP", "MX_RFC_PM", "AR_CUIT"]
    assert all(m["confidence"] == "alta" for m in found)


def test_identify_lecturas_alternativas():
    assert any(m["code"] == "AR_CUIT" for m in ids.identify("20123456786"))


def test_compare_with_subject_descarta_y_confirma():
    curp = "PEGJ800101HDFRRN03"
    otro = ids.compare_with_subject({"code": "MX_CURP", "value": curp},
                                    {"nombre": "Juan Pérez García", "fechaNacimiento": "1975-03-02"})
    assert otro["veredicto"] == "descartado"
    mismo = ids.compare_with_subject({"code": "MX_CURP", "value": curp},
                                     {"nombre": "Juan Pérez García", "fechaNacimiento": "1980-01-01", "sexo": "M",
                                      "entidadNacimiento": "Ciudad de México"})
    assert mismo["veredicto"] == "consistente"
    assert all(c["resultado"] == "coincide" for c in mismo["checks"])
    solo_nombre = ids.compare_with_subject({"code": "MX_RFC_PF", "value": "PEGJ800101AB6"},
                                           {"nombre": "Juan Pérez García"})
    assert solo_nombre["veredicto"] == "indicio"
    empresa = ids.compare_with_subject({"code": "MX_RFC_PM", "value": "GBI810615RI8"},
                                       {"tipo": "persona", "nombre": "Grupo Bimbo"})
    assert empresa["veredicto"] == "descartado", "un RFC de empresa no puede ser de una persona"


def test_compare_with_subject_dni_embebido_en_cuit():
    r = ids.compare_with_subject({"code": "AR_CUIT", "value": "20-12345678-6"}, {"ids": {"AR_DNI": "12.345.679"}})
    assert r["veredicto"] == "descartado"


def test_catalogo_cada_identificador_tiene_ficha_y_ejemplo_valido():
    cat = ids.catalog()
    fichas = {e["code"] for e in cat["identificadores"]}
    assert [d.code for d in ids.DEFINITIONS if d.code not in fichas] == [], "definiciones sin ficha"
    countries = {d.code: d.country for d in ids.DEFINITIONS}
    for e in cat["identificadores"]:
        v = ids.validate_id(e["code"], e["ejemplo"])["validation"]
        assert v["ok"] and v["checksumOk"] is not False, f"{e['code']}: el ejemplo {e['ejemplo']} no es válido"
        assert cat["paises"].get(countries[e["code"]]), f"{e['code']}: país sin nombre"


def test_codigo_desconocido():
    with pytest.raises(ValueError):
        ids.validate_id("XX_NADA", "123")


# ───────────────────────── 2. Diferenciales contra python-stdnum ─────────────────────────

def _fixtures_by_code():
    with open(os.path.join(FIX, "ids-fixtures.json"), encoding="utf-8") as f:
        cases = json.load(f)
    by = defaultdict(list)
    for c in cases:
        by[c["code"]].append(c)
    return sorted(by.items())


@pytest.mark.parametrize("code,cases", _fixtures_by_code(), ids=lambda x: x if isinstance(x, str) else "")
def test_coincide_con_python_stdnum(code, cases):
    fails = []
    for c in cases:
        v = ids.validate_id(code, c["value"])["validation"]
        # En comparaciones de verificador, un valor con estructura inválida no llega a calcularlo.
        if c["compare"] == "checksum" and v["checksumOk"] is None:
            continue
        got = v["ok"] if c["compare"] == "ok" else v["checksumOk"] is True
        if got != c["expected"]:
            fails.append(f"{c['value']}: esperado {c['expected']}, obtenido {got} {v['errors']}")
    assert fails == []


# ───────────────────────── 3. Golden contra la versión TypeScript del BFF ─────────────────────────

@pytest.fixture(scope="module")
def golden():
    with gzip.open(os.path.join(FIX, "ids-golden.json.gz"), "rt", encoding="utf-8") as f:
        g = json.load(f)
    # Mismo año que cuando se generó: los años de dos dígitos eligen siglo según el año en curso.
    _util._FIXED_YEAR = int(g["generated"][:4])
    yield g
    _util._FIXED_YEAR = None


def _same(x):
    return json.loads(json.dumps(x, ensure_ascii=False))


def _kw(o, find=False):
    m = {"countries": "countries", "codes": "codes", "includeInternational": "include_international",
         "entity": "entity"}
    if find:
        m.update({"contextWindow": "context_window", "includeWeak": "include_weak"})
    return {m[k]: v for k, v in o.items() if k in m}


def test_golden_validate(golden):
    bad = [c["in"] for c in golden["validate"]
           if _same(ids.validate_id(c["in"]["code"], c["in"]["value"])) != c["out"]]
    assert bad == [], f"{len(bad)} diferencias, p. ej. {bad[:3]}"


def test_golden_identify(golden):
    bad = [c["in"] for c in golden["identify"]
           if _same(ids.identify(c["in"]["value"], **_kw(c["in"]["opts"]))) != c["out"]]
    assert bad == [], f"{len(bad)} diferencias, p. ej. {bad[:3]}"


def test_golden_find_identifiers(golden):
    bad = [c["in"] for c in golden["find"]
           if _same(ids.find_identifiers(c["in"]["text"], **_kw(c["in"]["opts"], True))) != c["out"]]
    assert bad == [], f"{len(bad)} diferencias, p. ej. {bad[:3]}"


def test_golden_compare_with_subject(golden):
    bad = [c["in"] for c in golden["compare"]
           if _same(ids.compare_with_subject(c["in"]["match"], c["in"]["subject"])) != c["out"]]
    assert bad == [], f"{len(bad)} diferencias, p. ej. {bad[:3]}"


def test_golden_claves_de_nombre(golden):
    for c in golden["names"]:
        parts = ids.split_full_name(c["in"])
        got = {"parts": parts, "rfc": [ids.rfc_person_keys(p) for p in parts], "curp": [ids.curp_keys(p) for p in parts]}
        assert _same(got) == c["out"], c["in"]
    for c in golden["companies"]:
        assert ids.rfc_company_keys(c["in"]) == c["out"], c["in"]


def test_golden_cubre_casos_variados(golden):
    assert len(golden["validate"]) > 6000 and len(golden["find"]) > 700 and len(golden["compare"]) > 1300
    veredictos = {c["out"]["veredicto"] for c in golden["compare"]}
    assert {"descartado", "consistente", "indicio", "dudoso", "sin_datos"} <= veredictos
