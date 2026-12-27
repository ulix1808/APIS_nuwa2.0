"""Identificadores de Europa (port de lib/ids/defs/europe.ts)."""

from __future__ import annotations

import re
from typing import Dict, List

from ._util import IdDef, clean, date_from_yy, luhn_valid, mod11_10, result, weighted_sum, with_checksum


def _fm(p: str, s: str) -> bool:
    return re.fullmatch(p, s) is not None


# ─────────────────────────────── España ───────────────────────────────

ES_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"


def _es_dni_validate(n: str):
    if not _fm(r"[0-9]{8}[A-Z]", n):
        return result(["Estructura inválida (8 dígitos + letra)."])
    return with_checksum([], ES_LETTERS[int(n[:8]) % 23] == n[8], True, [], "letra de control")


ES_DNI = IdDef(
    "ES_DNI", "ES", "persona", "verificado", True, ["DNI", "NIF", "Documento Nacional de Identidad"],
    [(r"[0-9]{8}-?[A-Z]", False)],
    _es_dni_validate,
    decode=lambda n: {"entity": "persona", "holderType": "Persona física española",
                      "notes": ["El DNI es también el NIF de la persona."]},
)


def _es_nie_validate(n: str):
    if not _fm(r"[XYZ][0-9]{7}[A-Z]", n):
        return result(["Estructura inválida (X/Y/Z + 7 dígitos + letra)."])
    num = int(str("XYZ".find(n[0])) + n[1:8])
    return with_checksum([], ES_LETTERS[num % 23] == n[8], True, [], "letra de control")


ES_NIE = IdDef(
    "ES_NIE", "ES", "persona", "verificado", True, ["NIE", "Número de Identidad de Extranjero", "NIF"],
    [(r"[XYZ]-?[0-9]{7}-?[A-Z]", False)],
    _es_nie_validate,
    decode=lambda n: {"entity": "persona", "holderType": "Persona física extranjera"},
)

ES_CIF_TYPES = {
    "A": "Sociedad anónima", "B": "Sociedad de responsabilidad limitada", "C": "Sociedad colectiva",
    "D": "Sociedad comanditaria", "E": "Comunidad de bienes", "F": "Sociedad cooperativa",
    "G": "Asociación o fundación", "H": "Comunidad de propietarios", "J": "Sociedad civil", "N": "Entidad extranjera",
    "P": "Corporación local", "Q": "Organismo público", "R": "Congregación religiosa",
    "S": "Órgano de la Administración del Estado", "U": "Unión temporal de empresas", "V": "Otro tipo",
    "W": "Establecimiento permanente de no residente",
}


def _es_cif_validate(n: str):
    if not _fm(r"[ABCDEFGHJNPQRSUVW][0-9]{7}[0-9A-J]", n):
        return result(["Estructura inválida (letra + 7 dígitos + control)."])
    body = n[1:8]
    check = 0
    for d in range(10):
        if luhn_valid(body + str(d)):
            check = d
            break
    ok = n[8] == str(check) or n[8] == "JABCDEFGHI"[check]
    return with_checksum([], ok, True, [], "carácter de control")


ES_CIF = IdDef(
    "ES_CIF", "ES", "empresa", "verificado", True, ["CIF", "NIF", "Código de Identificación Fiscal"],
    [(r"[ABCDEFGHJNPQRSUVW]-?[0-9]{7}-?[0-9A-J]", False)],
    _es_cif_validate,
    decode=lambda n: clean({"entity": "empresa", "holderType": ES_CIF_TYPES.get(n[0]),
                            "place": f"Código de provincia {n[1:3]}"}),
)

# ──────────────────────────── Reino Unido ────────────────────────────

GB_CO_PREFIX = {
    "SC": "Escocia", "NI": "Irlanda del Norte", "OC": "LLP (Inglaterra y Gales)", "SO": "LLP (Escocia)",
    "NC": "LLP (Irlanda del Norte)", "LP": "Limited partnership (Inglaterra y Gales)",
    "SL": "Limited partnership (Escocia)", "NL": "Limited partnership (Irlanda del Norte)",
    "FC": "Sociedad extranjera con sucursal", "SE": "Sociedad europea (SE)", "IP": "Industrial and provident society",
    "RC": "Royal Charter", "CE": "CIO (Inglaterra y Gales)", "CS": "CIO (Escocia)",
    "GE": "Agrupación europea de interés económico",
}


def _gb_company_place(n: str) -> str:
    if re.match(r"[A-Z]", n):
        return GB_CO_PREFIX.get(n[:2]) or f"Prefijo {n[:2]}"
    return "Inglaterra y Gales"


GB_COMPANY = IdDef(
    "GB_COMPANY", "GB", "empresa", "ninguno", False,
    ["Company number", "Companies House", "Registered number", "Registered in England", "Company No", "CRN"],
    [(r"(?:SC|NI|OC|SO|NC|LP|SL|NL|FC|SE|IP|RC|CE|CS|GE)[0-9]{6}", True), (r"[0-9]{8}", True)],
    lambda n: result() if _fm(r"[A-Z]{2}[0-9]{6}|[0-9]{8}", n)
    else result(["Deben ser 8 caracteres (8 dígitos o 2 letras + 6 dígitos)."]),
    decode=lambda n: {"entity": "empresa", "holderType": "Sociedad registrada en Companies House",
                      "place": _gb_company_place(n)},
)


def _gb_utr_validate(n: str):
    if not _fm(r"[0-9]{10}", n):
        return result(["Deben ser 10 dígitos."])
    s = weighted_sum(n[1:], [6, 7, 8, 9, 10, 5, 4, 3, 2]) % 11
    return with_checksum([], "21987654321"[s] == n[0], True)


GB_UTR = IdDef(
    "GB_UTR", "GB", "ambos", "verificado", True, ["UTR", "Unique Taxpayer Reference", "HMRC"],
    [(r"[0-9]{5} ?[0-9]{5}", True)],
    _gb_utr_validate,
    normalize=lambda r: re.sub(r"^K", "", re.sub(r"\s", "", r.upper())),
    decode=lambda n: {"notes": ["Lo emite HMRC tanto a personas (Self Assessment) como a sociedades (Corporation Tax)."]},
)


def _gb_nino_validate(n: str):
    if not _fm(r"[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z][0-9]{6}[A-D]", n):
        return result(["Estructura inválida (2 letras + 6 dígitos + A-D)."])
    if n[:2] in ("BG", "GB", "NK", "KN", "TN", "NT", "ZZ"):
        return result(["Prefijo nunca asignado."])
    return result()


GB_NINO = IdDef(
    "GB_NINO", "GB", "persona", "ninguno", False, ["NINO", "National Insurance number", "NI number"],
    [(r"[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z] ?[0-9]{2} ?[0-9]{2} ?[0-9]{2} ?[A-D]", False)],
    _gb_nino_validate,
    decode=lambda n: {"entity": "persona", "holderType": "Persona física"},
)

# ────────────────────────────── Alemania ──────────────────────────────


def _de_idnr_validate(n: str):
    if not _fm(r"[1-9][0-9]{10}", n):
        return result(["Deben ser 11 dígitos y no empezar con 0."])
    counts: Dict[str, int] = {}
    for c in n[:10]:
        counts[c] = counts.get(c, 0) + 1
    rep = [c for c in counts.values() if c > 1]
    errors = ["Los primeros 10 dígitos deben tener exactamente un dígito repetido 2 o 3 veces."] \
        if len(rep) != 1 or rep[0] not in (2, 3) else []
    return with_checksum(errors, mod11_10(n) == 1, True)


DE_IDNR = IdDef(
    "DE_IDNR", "DE", "persona", "verificado", True,
    ["Steuer-ID", "Steueridentifikationsnummer", "IdNr", "Identifikationsnummer", "TIN"],
    [(r"[1-9][0-9] ?[0-9]{3} ?[0-9]{3} ?[0-9]{3}", True)],
    _de_idnr_validate,
    decode=lambda n: {"entity": "persona", "holderType": "Persona física",
                      "notes": ["Número de por vida asignado por el BZSt; no codifica datos."]},
)


def _de_ust_validate(n: str):
    if not _fm(r"[1-9][0-9]{8}", n):
        return result(["Deben ser DE + 9 dígitos."])
    return with_checksum([], mod11_10(n) == 1, True)


DE_USTIDNR = IdDef(
    "DE_USTIDNR", "DE", "empresa", "verificado", True,
    ["USt-IdNr", "Umsatzsteuer-Identifikationsnummer", "VAT", "USt-ID"],
    [(r"DE ?[0-9]{9}", False)],
    _de_ust_validate,
    normalize=lambda r: re.sub(r"^DE", "", re.sub(r"\s", "", r.upper())),
    decode=lambda n: {"entity": "empresa", "holderType": "Empresa con registro de IVA"},
    format=lambda n: f"DE{n}",
)

DE_HR_TYPES = {
    "HRA": "Comerciante individual o sociedad de personas (OHG, KG)", "HRB": "Sociedad de capital (GmbH, AG, UG)",
    "GNR": "Cooperativa (eG)", "PR": "Sociedad de profesionales (PartG)", "VR": "Asociación (e.V.)",
    "GSR": "Sociedad civil (GbR)",
}

# El \b de JavaScript solo conoce [A-Za-z0-9_]; aquí se escribe explícito para no depender de Unicode.
_ASCII_B = r"(?:(?<=[A-Za-z0-9_])(?![A-Za-z0-9_])|(?<![A-Za-z0-9_])(?=[A-Za-z0-9_]))"

DE_HANDELSREGISTER = IdDef(
    "DE_HANDELSREGISTER", "DE", "empresa", "ninguno", False,
    ["Handelsregister", "Registergericht", "Amtsgericht", "HRB", "HRA"],
    [(r"(?:HRA|HRB|GnR|GsR|PR|VR) ?[0-9]{1,6}(?: ?[A-Z]{1,2}" + _ASCII_B + r")?", False)],
    lambda n: result() if _fm(r"(HRA|HRB|GNR|GSR|PR|VR)[0-9]{1,6}[A-Z]{0,2}", n)
    else result(["Estructura inválida (tipo de registro + número)."]),
    normalize=lambda r: re.sub(r"\s", "", r.upper()),
    decode=lambda n: clean({
        "entity": "empresa", "holderType": DE_HR_TYPES.get(re.match(r"(HRA|HRB|GNR|GSR|PR|VR)", n).group(1)),
        "notes": ["El número solo es único junto con el juzgado de registro (Amtsgericht): pídelo siempre con la ciudad."],
    }),
)

# ─────────────────────────────── Francia ───────────────────────────────

FR_SIREN = IdDef(
    "FR_SIREN", "FR", "empresa", "verificado", True, ["SIREN", "RCS", "INSEE", "immatriculée"],
    [(r"[0-9]{3} ?[0-9]{3} ?[0-9]{3}", True)],
    lambda n: with_checksum([], luhn_valid(n), True) if _fm(r"[0-9]{9}", n) else result(["Deben ser 9 dígitos."]),
    decode=lambda n: {"entity": "empresa", "holderType": "Empresa (unidad legal)"},
    format=lambda n: f"{n[:3]} {n[3:6]} {n[6:]}",
)


def _fr_siret_validate(n: str):
    if not _fm(r"[0-9]{14}", n):
        return result(["Deben ser 14 dígitos."])
    errors = [] if luhn_valid(n[:9]) else ["El SIREN contenido (primeros 9 dígitos) no es válido."]
    # La Poste usa un algoritmo propio para sus establecimientos.
    if n.startswith("356000000") and n != "35600000000048":
        ok = sum(int(c) for c in n) % 5 == 0
    else:
        ok = luhn_valid(n)
    return with_checksum(errors, ok, True)


FR_SIRET = IdDef(
    "FR_SIRET", "FR", "empresa", "verificado", True, ["SIRET", "INSEE", "établissement"],
    [(r"[0-9]{3} ?[0-9]{3} ?[0-9]{3} ?[0-9]{5}", True)],
    _fr_siret_validate,
    decode=lambda n: {"entity": "empresa", "holderType": "Establecimiento de una empresa",
                      "embedded": [{"code": "FR_SIREN", "value": n[:9]}]},
)


def _fr_tva_validate(n: str):
    if not _fm(r"[0-9]{11}", n):
        return result(["Deben ser FR + 2 dígitos de clave + SIREN."])
    errors = [] if luhn_valid(n[2:]) else ["El SIREN contenido no es válido."]
    key = (12 + 3 * (int(n[2:]) % 97)) % 97
    return with_checksum(errors, str(key).zfill(2) == n[:2], True, [], "clave")


FR_TVA = IdDef(
    "FR_TVA", "FR", "empresa", "verificado", True, ["TVA", "numéro de TVA intracommunautaire", "VAT"],
    [(r"FR ?[0-9]{2} ?[0-9]{9}", False)],
    _fr_tva_validate,
    normalize=lambda r: re.sub(r"^FR", "", re.sub(r"\s", "", r.upper())),
    decode=lambda n: {"entity": "empresa", "holderType": "Empresa con registro de IVA",
                      "embedded": [{"code": "FR_SIREN", "value": n[2:]}]},
    format=lambda n: f"FR{n}",
)


def _fr_nir_validate(n: str):
    if not _fm(r"[12][0-9]{4}([0-9]{2}|2A|2B)[0-9]{8}", n):
        return result(["Estructura inválida (15 caracteres)."])
    dep = n[5:7]
    num = n[:5] + ("19" if dep == "2A" else "18" if dep == "2B" else dep) + n[7:13]
    key = 97 - int(num) % 97
    return with_checksum([], str(key).zfill(2) == n[13:], True, [], "clave")


def _fr_nir_decode(n: str):
    m = int(n[3:5])
    date = date_from_yy(int(n[1:3]), m, 1, "nacimiento") if 1 <= m <= 12 else None
    if date:
        date.pop("day", None)
    dep = n[5:7]
    return clean({
        "entity": "persona", "holderType": "Persona física", "sex": "M" if n[0] == "1" else "F", "date": date,
        "place": "Nacido en el extranjero" if dep == "99" else f"Departamento de nacimiento {dep}",
        "notes": ["Codifica año y mes de nacimiento, no el día."],
    })


FR_NIR = IdDef(
    "FR_NIR", "FR", "persona", "verificado", True, ["NIR", "numéro de sécurité sociale", "INSEE", "sécurité sociale"],
    [(r"[12] ?[0-9]{2} ?[0-9]{2} ?(?:[0-9]{2}|2A|2B) ?[0-9]{3} ?[0-9]{3} ?[0-9]{2}", True)],
    _fr_nir_validate,
    decode=_fr_nir_decode,
)

EUROPE: List[IdDef] = [
    ES_DNI, ES_NIE, ES_CIF, GB_COMPANY, GB_UTR, GB_NINO, DE_IDNR, DE_USTIDNR, DE_HANDELSREGISTER,
    FR_SIREN, FR_SIRET, FR_TVA, FR_NIR,
]
