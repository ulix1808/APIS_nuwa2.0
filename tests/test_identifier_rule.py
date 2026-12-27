"""Regla RFC/CURP (Ulises, 21 dic 2026): mismos casos que lib/__tests__/subject-identifier-check.test.ts del BFF."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cdk" / "lambdas"))

import identifier_rule as r  # noqa: E402

PF = "GARD850101AB6"
PM = "OEP140101F31"
CURP = "GARD850101HDFRRN04"


def cmp(a, b):
    c = r.compare_subject_identifier(a, b)
    return [c.outcome, c.reason]


def test_sid01_mismo_rfc_o_curp_confirma():
    assert cmp(PF, "gard-850101-ab6") == ["same", "equal"]
    assert cmp(PM, PM) == ["same", "equal"]
    assert cmp(CURP, CURP) == ["same", "equal"]


def test_sid02_otro_rfc_o_curp_valido_descarta():
    assert cmp(PF, "GARD900202AB5") == ["other", "different"]
    assert cmp(PM, "OEP131231EZ6") == ["other", "different"]
    assert cmp(PF, PM) == ["other", "different"]
    assert cmp(CURP, "GARD900202HDFRRN05") == ["other", "different"]


def test_sid03_solo_homoclave_por_revisar():
    assert cmp(PF, "GARD850101XY7") == ["review", "homoclave"]
    assert cmp(CURP, "GARD850101HDFRRN12") == ["review", "homoclave"]


def test_sid04_rfc_contra_curp_nunca_descarta():
    assert cmp(PF, CURP) == ["none", None]
    assert cmp(PF, "GARD900202HDFRRN05") == ["review", "rfc_vs_curp"]
    assert cmp(PM, CURP) == ["review", "rfc_vs_curp"]


def test_sid05_generico_incompleto_o_texto_no_decide():
    for i in ["XAXX010101000", "XEXX010101000", "GARD850101", "", "G12345678", "sin dato", "GARD851399AB6"]:
        assert cmp(PF, i) == ["none", None], i
        assert cmp(i, PF) == ["none", None], i


def test_sid06_verificador_que_no_corresponde_no_descarta():
    assert cmp(PF, "GARD900202AB9") == ["review", "check_digit"]
    assert cmp(CURP, "GARD900202HDFRRN09") == ["review", "check_digit"]


def test_sid07_textos_en_los_dos_idiomas():
    assert r.subject_identifier_note(r.compare_subject_identifier(PF, "GARD900202AB5")).startswith("Otro RFC: ")
    assert "un RFC distinto al del sujeto" in r.subject_identifier_note(r.compare_subject_identifier(PF, "GARD900202AB5"))
    assert r.subject_identifier_note(r.compare_subject_identifier(CURP, "GARD900202HDFRRN05")).startswith("Otra CURP: ")
    assert r.subject_identifier_note(r.compare_subject_identifier(PF, "GARD850101XY7"), "en").startswith("To review")
    assert r.subject_identifier_note(r.IdCheck("none")) == ""


def test_lo_que_codifica_el_identificador():
    assert r.decoded_summary(CURP) == "CURP GARD850101HDFRRN04: nacimiento 1985-01-01, hombre, Ciudad de México"
    assert r.decoded_summary(PM) == "RFC OEP140101F31: constitución 2014-01-01"
    assert r.decoded_summary("XAXX010101000") == ""
    assert r.birth_date(PF) == "1985-01-01"
    assert r.birth_date(PM) is None
