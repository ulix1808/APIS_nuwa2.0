"""Identificadores de América (port de lib/ids/defs/americas.ts)."""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from ._util import (IdDef, js_char, _now_year, at, clean, date_from_yy, default_normalize, full_date, luhn_valid,
                    result, weighted_sum, with_checksum)
from .names_mx import CURP_BLACKLIST, RFC_BLACKLIST


def _fm(p: str, s: str) -> bool:
    return re.fullmatch(p, s) is not None


def _yymmdd(s: str, kind: str):
    return date_from_yy(int(s[0:2]), int(s[2:4]), int(s[4:6]), kind)


# ───────────────────────────── México ─────────────────────────────

MX_ALPHA_RFC = "0123456789ABCDEFGHIJKLMN&OPQRSTUVWXYZ Ñ"
MX_ALPHA_CURP = "0123456789ABCDEFGHIJKLMNÑOPQRSTUVWXYZ"


def rfc_check_digit(body: str) -> str:
    n = ("   " + body)[-12:]
    s = 0
    for i in range(12):
        s += MX_ALPHA_RFC.find(n[i]) * (13 - i)
    return MX_ALPHA_RFC[(11 - s) % 11]


MX_STATES: Dict[str, str] = {
    "AS": "Aguascalientes", "BC": "Baja California", "BS": "Baja California Sur", "CC": "Campeche", "CL": "Coahuila",
    "CM": "Colima", "CS": "Chiapas", "CH": "Chihuahua", "DF": "Ciudad de México", "DG": "Durango", "GT": "Guanajuato",
    "GR": "Guerrero", "HG": "Hidalgo", "JC": "Jalisco", "MC": "Estado de México", "MN": "Michoacán", "MS": "Morelos",
    "NT": "Nayarit", "NL": "Nuevo León", "OC": "Oaxaca", "PL": "Puebla", "QT": "Querétaro", "QR": "Quintana Roo",
    "SP": "San Luis Potosí", "SL": "Sinaloa", "SR": "Sonora", "TC": "Tabasco", "TS": "Tamaulipas", "TL": "Tlaxcala",
    "VZ": "Veracruz", "YN": "Yucatán", "ZS": "Zacatecas", "NE": "Nacido en el extranjero",
}


def _rfc_common(n: str, prefix_len: int):
    errors: List[str] = []
    warnings: List[str] = []
    pat = r"[A-ZÑ&]{4}[0-9]{6}([A-Z0-9]{3})?" if prefix_len == 4 else r"[A-ZÑ&]{3}[0-9]{6}[A-Z0-9]{3}"
    if not _fm(pat, n):
        return ["Estructura inválida."], warnings, None
    d = n[prefix_len:prefix_len + 6]
    if not _yymmdd(d, "nacimiento"):
        errors.append("La fecha codificada no existe.")
    if prefix_len == 4 and n[:4] in RFC_BLACKLIST:
        errors.append("Las 4 letras forman una palabra que el SAT nunca asigna.")
    checksum_ok: Optional[bool] = None
    if len(n) == prefix_len + 9:
        hc = n[-3:]
        if not _fm(r"[1-9A-V][1-9A-Z][0-9A]", hc):
            warnings.append("La homoclave tiene caracteres poco comunes.")
        checksum_ok = rfc_check_digit(n[:-1]) == n[-1]
        if not checksum_ok:
            warnings.append("El dígito verificador no corresponde (no invalida: hay RFC reales que no lo cumplen).")
    else:
        warnings.append("RFC sin homoclave (10 caracteres): solo se puede validar la estructura.")
    return errors, warnings, checksum_ok


def _rfc_validate(prefix_len: int):
    def v(n: str):
        e, w, c = _rfc_common(n, prefix_len)
        return result(e, c, w)
    return v


MX_RFC_PF = IdDef(
    "MX_RFC_PF", "MX", "persona", "verificado", False, ["RFC", "Registro Federal de Contribuyentes"],
    [(r"[A-ZÑ&]{4}[ -]?[0-9]{6}[ -]?[A-Z0-9]{3}", False)],
    _rfc_validate(4),
    decode=lambda n: clean({"entity": "persona", "holderType": "Persona física", "nameKey": n[:4],
                            "date": _yymmdd(n[4:10], "nacimiento")}),
    format=lambda n: n,
)

MX_RFC_PM = IdDef(
    "MX_RFC_PM", "MX", "empresa", "verificado", False, ["RFC", "Registro Federal de Contribuyentes"],
    [(r"[A-ZÑ&]{3}[ -]?[0-9]{6}[ -]?[A-Z0-9]{3}", False)],
    _rfc_validate(3),
    decode=lambda n: clean({"entity": "empresa", "holderType": "Persona moral", "nameKey": n[:3],
                            "date": _yymmdd(n[3:9], "constitucion")}),
)


def curp_check_digit(n: str) -> str:
    s = 0
    for i in range(17):
        s += MX_ALPHA_CURP.find(n[i]) * (18 - i)
    return str((10 - s % 10) % 10)


def _curp_year(n: str) -> int:
    return int(n[4:6]) + (1900 if n[16] in "0123456789" else 2000)


def _curp_validate(n: str):
    if not _fm(r"[A-Z]{4}[0-9]{6}[HMX][A-Z]{5}[0-9A-Z][0-9]", n):
        return result(["Estructura inválida."])
    errors: List[str] = []
    warnings: List[str] = []
    if not full_date(_curp_year(n), int(n[6:8]), int(n[8:10]), "nacimiento"):
        errors.append("La fecha de nacimiento no existe.")
    if n[11:13] not in MX_STATES:
        errors.append("La clave de entidad federativa no existe.")
    if n[:4] in CURP_BLACKLIST:
        errors.append("Las 4 letras forman una palabra que RENAPO nunca asigna.")
    if n[10] == "X":
        warnings.append("Sexo «X» (no binario): reconocido en algunas entidades desde 2023.")
    return with_checksum(errors, curp_check_digit(n) == n[17], True, warnings)


MX_CURP = IdDef(
    "MX_CURP", "MX", "persona", "verificado", True, ["CURP", "Clave Única de Registro de Población"],
    [(r"[A-Z]{4}[0-9]{6}[HMX][A-Z]{5}[0-9A-Z][0-9]", False)],
    _curp_validate,
    decode=lambda n: clean({
        "entity": "persona", "holderType": "Persona física", "nameKey": n[:4],
        "date": full_date(_curp_year(n), int(n[6:8]), int(n[8:10]), "nacimiento"),
        "sex": "M" if n[10] == "H" else "F" if n[10] == "M" else "X",
        "place": MX_STATES.get(n[11:13]),
        "extra": {"entidad": n[11:13], "consonantesInternas": n[13:16]},
    }),
)

# ─────────────────────────── Estados Unidos ───────────────────────────

SSN_BLACKLIST = {"078051120", "457555462", "219099999"}


def _ssn_validate(n: str):
    if not _fm(r"[0-9]{9}", n):
        return result(["Deben ser 9 dígitos."])
    a, g, s = n[:3], n[3:5], n[5:]
    if a in ("000", "666") or a[0] == "9" or g == "00" or s == "0000":
        return result(["Área, grupo o serie no asignables."])
    if n in SSN_BLACKLIST:
        return result(["Número de ejemplo publicitario, nunca válido."])
    return result()


def _fmt_ssn(n: str) -> str:
    return f"{n[:3]}-{n[3:5]}-{n[5:]}"


US_SSN = IdDef(
    "US_SSN", "US", "persona", "ninguno", False,
    ["SSN", "Social Security", "Seguro Social", "Social Security Number", "TIN"],
    [(r"[0-9]{3}-[0-9]{2}-[0-9]{4}", True), (r"[0-9]{9}", True)],
    _ssn_validate,
    decode=lambda n: {"entity": "persona", "holderType": "Persona física",
                      "notes": ["Desde 2011 el SSN se asigna al azar: no codifica estado ni fecha."]},
    format=_fmt_ssn,
)

ITIN_GROUPS = {str(70 + i) for i in range(30)} - {"89", "93"}


def _itin_validate(n: str):
    if not _fm(r"9[0-9]{8}", n):
        return result(["Debe ser de 9 dígitos y empezar con 9."])
    if n[3:5] not in ITIN_GROUPS:
        return result(["El grupo (dígitos 4 y 5) no corresponde a un ITIN."])
    return result()


US_ITIN = IdDef(
    "US_ITIN", "US", "persona", "ninguno", False, ["ITIN", "Individual Taxpayer Identification Number", "TIN"],
    [(r"9[0-9]{2}-[0-9]{2}-[0-9]{4}", True), (r"9[0-9]{8}", True)],
    _itin_validate,
    decode=lambda n: {"entity": "persona",
                      "holderType": "Persona física sin derecho a SSN (residentes y no residentes)"},
    format=_fmt_ssn,
)

EIN_CAMPUS: Dict[str, str] = {}
for _lst, _campus in [
    ("01,02,03,04,05,06,11,13,14,16,21,22,23,25,34,51,52,54,55,56,57,58,59,65", "Brookhaven"), ("10,12", "Andover"),
    ("15,24", "Fresno"), ("20,26,27,45,46,47,81,82,83,84", "Internet"), ("30,32,35,36,37,38,61", "Cincinnati"),
    ("31", "Small Business Administration"),
    ("33,39,41,42,43,48,62,63,64,66,68,71,72,73,74,75,76,77,85,86,87,88,91,92,93,98,99", "Philadelphia"),
    ("40,44", "Kansas City"), ("50,53", "Austin"), ("60,67", "Atlanta"), ("80,90", "Ogden"), ("94,95", "Memphis"),
]:
    for _p in _lst.split(","):
        EIN_CAMPUS[_p] = _campus


def _ein_validate(n: str):
    if not _fm(r"[0-9]{9}", n):
        return result(["Deben ser 9 dígitos."])
    if n[:2] not in EIN_CAMPUS:
        return result(["El prefijo no corresponde a ninguna oficina del IRS."])
    return result()


US_EIN = IdDef(
    "US_EIN", "US", "empresa", "ninguno", False,
    ["EIN", "Employer Identification Number", "FEIN", "Federal Tax ID", "Tax ID", "TIN", "IRS"],
    [(r"[0-9]{2}-[0-9]{7}", True), (r"[0-9]{9}", True)],
    _ein_validate,
    decode=lambda n: {"entity": "empresa", "holderType": "Empresa, fideicomiso o patrón",
                      "place": f"Oficina IRS: {EIN_CAMPUS.get(n[:2])}"},
    format=lambda n: f"{n[:2]}-{n[2:]}",
)

# ─────────────────────────────── Canadá ───────────────────────────────


def _ca_sin_validate(n: str):
    if not _fm(r"[0-9]{9}", n):
        return result(["Deben ser 9 dígitos."])
    if n[0] in "08":
        return result(["No puede empezar con 0 ni 8."])
    return with_checksum([], luhn_valid(n), True)


CA_SIN = IdDef(
    "CA_SIN", "CA", "persona", "verificado", True, ["SIN", "Social Insurance Number", "NAS", "numéro d'assurance sociale"],
    [(r"[0-9]{3}[ -][0-9]{3}[ -][0-9]{3}", True), (r"[0-9]{9}", True)],
    _ca_sin_validate,
    decode=lambda n: clean({
        "entity": "persona", "holderType": "Persona física",
        "notes": ["Empieza con 9: residente temporal (no ciudadano ni residente permanente)."] if n[0] == "9" else None,
    }),
    format=lambda n: f"{n[:3]}-{n[3:6]}-{n[6:]}",
)


def _ca_bn_validate(n: str):
    if not _fm(r"[0-9]{9}(R[CMPTRZ][0-9]{4})?", n):
        return result(["Estructura inválida (9 dígitos, opcionalmente + programa RT0001)."])
    return with_checksum([], luhn_valid(n[:9]), True)


CA_BN = IdDef(
    "CA_BN", "CA", "empresa", "verificado", True, ["BN", "Business Number", "CRA", "numéro d'entreprise", "NE"],
    [(r"[0-9]{9} ?R[CMPTRZ] ?[0-9]{4}", False), (r"[0-9]{9}", True)],
    _ca_bn_validate,
    decode=lambda n: clean({"entity": "empresa", "holderType": "Empresa u organización",
                            "extra": {"programa": n[9:11], "cuenta": n[11:]} if len(n) > 9 else None}),
)

# ───────────────────────────── Guatemala ─────────────────────────────

GT_DEPTOS = ["Guatemala", "El Progreso", "Sacatepéquez", "Chimaltenango", "Escuintla", "Santa Rosa", "Sololá",
             "Totonicapán", "Quetzaltenango", "Suchitepéquez", "Retalhuleu", "San Marcos", "Huehuetenango", "Quiché",
             "Baja Verapaz", "Alta Verapaz", "Petén", "Izabal", "Zacapa", "Chiquimula", "Jalapa", "Jutiapa"]


def gt_nit_check(body: str) -> str:
    s = 0
    for i, ch in enumerate(reversed(body)):
        s += int(ch) * (i + 2)
    c = (-s) % 11
    return "K" if c == 10 else str(c)


def _gt_nit_validate(n: str):
    if not _fm(r"[0-9]{1,11}[0-9K]", n):
        return result(["Estructura inválida."])
    return with_checksum([], gt_nit_check(n[:-1]) == n[-1], True)


GT_NIT = IdDef(
    "GT_NIT", "GT", "ambos", "verificado", True, ["NIT", "Número de Identificación Tributaria", "SAT"],
    [(r"[0-9]{1,11}-?[0-9K]", True)],
    _gt_nit_validate,
    normalize=lambda r: re.sub(r"^0+", "", default_normalize(r)),
    decode=lambda n: clean({"notes": ["Desde 2023 el NIT de personas nuevas son los primeros 9 dígitos de su CUI."]
                            if len(n) == 9 else None}),
    format=lambda n: f"{n[:-1]}-{js_char(n, -1)}",
)


def _gt_cui_validate(n: str):
    if not _fm(r"[0-9]{13}", n):
        return result(["Deben ser 13 dígitos."])
    dep = int(n[9:11])
    errors = ["El departamento (dígitos 10-11) no existe."] if dep < 1 or dep > 22 else []
    s = weighted_sum(n[:8], [2, 3, 4, 5, 6, 7, 8, 9]) % 11
    return with_checksum(errors, s != 10 and str(s) == n[8], False)


GT_CUI = IdDef(
    "GT_CUI", "GT", "persona", "documentado", False,
    ["CUI", "DPI", "Código Único de Identificación", "Documento Personal de Identificación", "RENAP"],
    [(r"[0-9]{4} ?[0-9]{5} ?[0-9]{4}", True)],
    _gt_cui_validate,
    decode=lambda n: {
        "entity": "persona", "holderType": "Persona física",
        "place": f"Nacido en {at(GT_DEPTOS, int(n[9:11]) - 1) or '¿?'} (municipio {n[11:]})",
        "embedded": [{"code": "GT_NIT", "value": n[:9]}],
    },
    format=lambda n: f"{n[:4]} {n[4:9]} {n[9:]}",
)

# ──────────────────────────── El Salvador ────────────────────────────


def _sv_dui_validate(n: str):
    if not _fm(r"[0-9]{9}", n):
        return result(["Deben ser 9 dígitos (8 + verificador)."])
    s = weighted_sum(n[:8], [9, 8, 7, 6, 5, 4, 3, 2])
    return with_checksum([], str((10 - s % 10) % 10) == n[8], False)


SV_DUI = IdDef(
    "SV_DUI", "SV", "persona", "documentado", False, ["DUI", "Documento Único de Identidad"],
    [(r"[0-9]{8}-[0-9]", True)],
    _sv_dui_validate,
    decode=lambda n: {"entity": "persona", "holderType": "Persona física",
                      "notes": ["Desde 2021 el DUI también es el NIT de los salvadoreños."]},
    format=lambda n: f"{n[:8]}-{js_char(n, 8)}",
)


def sv_nit_check(n: str) -> str:
    if n[10:13] <= "100":
        s = weighted_sum(n, [14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2])
        return str((s % 11) % 10)
    s = weighted_sum(n, [2, 7, 6, 5, 4, 3, 2, 7, 6, 5, 4, 3, 2])
    return str(((-s) % 11) % 10)


def _sv_nit_date(n: str, kind: str):
    return date_from_yy(int(n[8:10]), int(n[6:8]), int(n[4:6]), kind)


def _sv_nit_validate(n: str):
    if not _fm(r"[019][0-9]{13}", n):
        return result(["Deben ser 14 dígitos y empezar con 0, 1 o 9."])
    errors = [] if _sv_nit_date(n, "registro") else ["La fecha codificada no existe."]
    return with_checksum(errors, sv_nit_check(n) == n[13], False)


SV_NIT = IdDef(
    "SV_NIT", "SV", "ambos", "verificado", False, ["NIT", "Número de Identificación Tributaria"],
    [(r"[0-9]{4}-[0-9]{6}-[0-9]{3}-[0-9]", False), (r"[0-9]{14}", True)],
    _sv_nit_validate,
    decode=lambda n: clean({
        "place": "Extranjero" if n[0] == "9" else f"Municipio {n[:4]}",
        "date": _sv_nit_date(n, "nacimiento"),
        "notes": ["La fecha es de nacimiento (personas) o de constitución (empresas)."],
    }),
    format=lambda n: f"{n[:4]}-{n[4:10]}-{n[10:13]}-{js_char(n, 13)}",
)

# ───────────────────────────── Honduras ─────────────────────────────

HN_DEPTOS = ["Atlántida", "Colón", "Comayagua", "Copán", "Cortés", "Choluteca", "El Paraíso", "Francisco Morazán",
             "Gracias a Dios", "Intibucá", "Islas de la Bahía", "La Paz", "Lempira", "Ocotepeque", "Olancho",
             "Santa Bárbara", "Valle", "Yoro"]


def _hn_dni_validate(n: str):
    if not _fm(r"[0-9]{13}", n):
        return result(["Deben ser 13 dígitos."])
    dep, y = int(n[:2]), int(n[4:8])
    errors: List[str] = []
    if dep < 1 or dep > 18:
        errors.append("El departamento (dígitos 1-2) no existe.")
    if y < 1880 or y > _now_year():
        errors.append("El año (dígitos 5-8) no es plausible.")
    return result(errors)


HN_DNI = IdDef(
    "HN_DNI", "HN", "persona", "ninguno", False, ["DNI", "identidad", "RNP", "Documento Nacional de Identificación"],
    [(r"[0-9]{4}-[0-9]{4}-[0-9]{5}", False), (r"[0-9]{13}", True)],
    _hn_dni_validate,
    decode=lambda n: {
        "entity": "persona", "holderType": "Persona física",
        "place": f"{at(HN_DEPTOS, int(n[:2]) - 1) or '¿?'} (municipio {n[2:4]})",
        "date": {"year": int(n[4:8]), "kind": "nacimiento", "centuryCertain": True},
        "notes": ["El año es el de la inscripción del nacimiento; casi siempre coincide con el año de nacimiento."],
    },
    format=lambda n: f"{n[:4]}-{n[4:8]}-{n[8:]}",
)


def _hn_rtn_decode(n: str):
    dep = int(n[:2])
    # Personas: DNI (13) + 1 dígito. Empresas: suelen empezar con 0801 o 0501 y un año.
    return clean({"notes": ["En personas, los primeros 13 dígitos suelen ser su DNI."],
                  "embedded": [{"code": "HN_DNI", "value": n[:13]}] if 1 <= dep <= 18 else None})


HN_RTN = IdDef(
    "HN_RTN", "HN", "ambos", "ninguno", False, ["RTN", "Registro Tributario Nacional"],
    [(r"[0-9]{4}-?[0-9]{4}-?[0-9]{6}", True)],
    lambda n: result() if _fm(r"[0-9]{14}", n) else result(["Deben ser 14 dígitos."]),
    decode=_hn_rtn_decode,
)

# ───────────────────────────── Nicaragua ─────────────────────────────

NI_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXY"


def _ni_date(n: str):
    return date_from_yy(int(n[7:9]), int(n[5:7]), int(n[3:5]), "nacimiento")


def _ni_cedula_validate(n: str):
    if not _fm(r"[0-9]{13}[A-Y]", n):
        return result(["Estructura inválida (13 dígitos + letra)."])
    errors = [] if _ni_date(n) else ["La fecha de nacimiento no existe."]
    expected = NI_LETTERS[int(n[:13]) % 23]
    return with_checksum(errors, expected == n[13], False, [], "letra verificadora")


NI_CEDULA = IdDef(
    "NI_CEDULA", "NI", "persona", "documentado", False, ["cédula", "cédula de identidad", "CSE"],
    [(r"[0-9]{3}-?[0-9]{6}-?[0-9]{4}[A-Y]", False)],
    _ni_cedula_validate,
    decode=lambda n: clean({"entity": "persona", "holderType": "Persona física", "place": f"Municipio {n[:3]}",
                            "date": _ni_date(n)}),
    format=lambda n: f"{n[:3]}-{n[3:9]}-{n[9:]}",
)

NI_RUC_PJ = IdDef(
    "NI_RUC_PJ", "NI", "empresa", "ninguno", False, ["RUC", "Registro Único del Contribuyente", "DGI"],
    [(r"J[0-9]{13}", False)],
    lambda n: result() if _fm(r"J[0-9]{13}", n) else result(["Estructura inválida (J + 13 dígitos)."]),
    decode=lambda n: {"entity": "empresa", "holderType": "Persona jurídica",
                      "notes": ["Las personas físicas usan su cédula como RUC."]},
)

# ──────────────────────────── Costa Rica ────────────────────────────

CR_PROV = ["", "San José", "Alajuela", "Cartago", "Heredia", "Guanacaste", "Puntarenas", "Limón",
           "Naturalizado / nacido en el extranjero", "Casos especiales (partida especial)"]


def _cr_cedula_normalize(raw: str) -> str:
    s = re.sub(r"\s", "", raw)
    parts = s.split("-")
    if len(parts) == 3:
        return re.sub(r"^0", "", parts[0]) + parts[1].rjust(4, "0") + parts[2].rjust(4, "0")
    return re.sub(r"^0(?=[1-9][0-9]{8}$)", "", re.sub(r"\D", "", s, flags=re.ASCII))


CR_CEDULA = IdDef(
    "CR_CEDULA", "CR", "persona", "ninguno", False, ["cédula", "cédula de identidad", "cédula física", "TSE"],
    [(r"0?[1-9]-[0-9]{3,4}-[0-9]{3,4}", False), (r"[1-9][0-9]{8}", True)],
    lambda n: result() if _fm(r"[1-9][0-9]{8}", n) else result(["Deben ser 9 dígitos (provincia + tomo + asiento)."]),
    normalize=_cr_cedula_normalize,
    decode=lambda n: clean({"entity": "persona", "holderType": "Persona física", "place": at(CR_PROV, int(n[0]))}),
    format=lambda n: f"{js_char(n, 0)}-{n[1:5]}-{n[5:]}",
)

CR_JURIDICA_CLASES = {
    "101": "Sociedad anónima", "102": "Sociedad de responsabilidad limitada", "103": "Sociedad en comandita",
    "104": "Sociedad en nombre colectivo", "105": "Empresa individual de responsabilidad limitada", "002": "Asociación",
    "003": "Institución autónoma", "004": "Cooperativa", "006": "Fundación", "012": "Sucursal de sociedad extranjera",
}
CR_CPJ_3 = {"002", "003", "004", "005", "006", "007", "008", "009", "010", "011", "012", "013", "014", "101", "102",
            "103", "104", "105", "106", "107", "108", "109", "110"}


def _cr_juridica_validate(n: str):
    if not _fm(r"[2-5][0-9]{9}", n):
        return result(["Deben ser 10 dígitos y empezar con 2, 3, 4 o 5."])
    c = n[1:4]
    ok = (n[0] == "2" and c in ("100", "200", "300", "400")) or (n[0] == "3" and c in CR_CPJ_3) or \
        (n[0] == "4" and c == "000") or (n[0] == "5" and c == "001")
    return result() if ok else result(["La clase (dígitos 2-4) no corresponde al tipo de persona jurídica."])


def _cr_juridica_holder(n: str) -> str:
    if n[0] == "2":
        return "Gobierno o institución pública"
    if n[0] == "3":
        return CR_JURIDICA_CLASES.get(n[1:4]) or "Persona jurídica"
    if n[0] == "4":
        return "Entidad religiosa / especial"
    return "Persona jurídica (otras)"


CR_CEDULA_JURIDICA = IdDef(
    "CR_CEDULA_JURIDICA", "CR", "empresa", "ninguno", False, ["cédula jurídica", "Registro Nacional"],
    [(r"[2-5]-[0-9]{3}-[0-9]{6}", False), (r"[2-5][0-9]{9}", True)],
    _cr_juridica_validate,
    decode=lambda n: {"entity": "empresa", "holderType": _cr_juridica_holder(n)},
    format=lambda n: f"{js_char(n, 0)}-{n[1:4]}-{n[4:]}",
)

CR_DIMEX = IdDef(
    "CR_DIMEX", "CR", "persona", "ninguno", False,
    ["DIMEX", "Documento de Identidad Migratorio para Extranjeros", "cédula de residencia"],
    [(r"1[0-9]{10,11}", True)],
    lambda n: result() if _fm(r"1[0-9]{10,11}", n) else result(["Deben ser 11 o 12 dígitos y empezar con 1."]),
    decode=lambda n: {"entity": "persona", "holderType": "Extranjero residente"},
)

# ────────────────────────────── Panamá ──────────────────────────────

PA_PROV = ["", "Bocas del Toro", "Coclé", "Colón", "Chiriquí", "Darién", "Herrera", "Los Santos", "Panamá", "Veraguas",
           "Guna Yala", "Emberá-Wounaan", "Ngäbe-Buglé", "Panamá Oeste"]


def _pa_cedula_decode(n: str):
    pre = n.split("-")[0]
    m = re.fullmatch(r"(PE|E|N|1[0-3]|[1-9])(AV|PI)?", pre)
    g1, g2 = m.group(1), m.group(2)
    if g1 == "PE":
        place = "Panameño nacido en el extranjero"
    elif g1 == "E":
        place = "Extranjero residente"
    elif g1 == "N":
        place = "Naturalizado"
    else:
        place = at(PA_PROV, int(g1))
    notes = ["AV: inscrito antes de la vigencia del registro actual."] if g2 == "AV" else \
        ["PI: población indígena."] if g2 == "PI" else None
    return clean({"entity": "persona", "holderType": "Persona física", "place": place, "notes": notes})


PA_CEDULA = IdDef(
    "PA_CEDULA", "PA", "persona", "ninguno", False, ["cédula", "cédula de identidad personal", "Tribunal Electoral"],
    [(r"(?:PE|E|N|1[0-3]|[1-9])(?:AV|PI)?-[0-9]{1,4}-[0-9]{1,6}", True)],
    lambda n: result() if _fm(r"(PE|E|N|1[0-3]|[1-9])(AV|PI)?-[0-9]{1,4}-[0-9]{1,6}", n)
    else result(["Estructura inválida (p. ej. 8-123-4567, PE-12-345, E-8-12345)."]),
    normalize=lambda r: re.sub(r"\s", "", r.upper()),
    decode=_pa_cedula_decode,
)

PA_RUC = IdDef(
    "PA_RUC", "PA", "empresa", "ninguno", False,
    ["RUC", "Registro Único de Contribuyente", "DV", "Registro Público", "folio"],
    [(r"[0-9]{1,10}-[0-9]{1,4}-[0-9]{1,7}", True)],
    lambda n: result() if _fm(r"[0-9]{1,10}-[0-9]{1,4}-[0-9]{1,7}", n)
    else result(["Estructura inválida (folio-rollo-imagen o similar)."]),
    normalize=lambda r: re.sub(r"\s", "", r),
    decode=lambda n: {"entity": "empresa", "holderType": "Persona jurídica",
                      "notes": ["Personas naturales usan su cédula como RUC. El DV se publica aparte del RUC."]},
)

# ──────────────────────── República Dominicana ────────────────────────

DO_CEDULA = IdDef(
    "DO_CEDULA", "DO", "persona", "verificado", False, ["cédula", "cédula de identidad y electoral", "JCE"],
    [(r"[0-9]{3}-[0-9]{7}-[0-9]", False), (r"[0-9]{11}", True)],
    lambda n: with_checksum([], luhn_valid(n), False) if _fm(r"[0-9]{11}", n) else result(["Deben ser 11 dígitos."]),
    decode=lambda n: {"entity": "persona", "holderType": "Persona física",
                      "notes": ["Las personas físicas usan la cédula como RNC."]},
    format=lambda n: f"{n[:3]}-{n[3:10]}-{js_char(n, 10)}",
)


def _do_rnc_validate(n: str):
    if not _fm(r"[0-9]{9}", n):
        return result(["Deben ser 9 dígitos."])
    s = weighted_sum(n, [7, 9, 8, 6, 5, 4, 3, 2]) % 11
    return with_checksum([], str((10 - s) % 9 + 1) == n[8], False)


DO_RNC = IdDef(
    "DO_RNC", "DO", "empresa", "verificado", False, ["RNC", "Registro Nacional de Contribuyentes", "DGII"],
    [(r"[0-9]-[0-9]{2}-[0-9]{5}-[0-9]", False), (r"[0-9]{9}", True)],
    _do_rnc_validate,
    decode=lambda n: {"entity": "empresa", "holderType": "Persona jurídica"},
    format=lambda n: f"{js_char(n, 0)}-{n[1:3]}-{n[3:8]}-{js_char(n, 8)}",
)

# ───────────────────────────── Colombia ─────────────────────────────

CO_CC = IdDef(
    "CO_CC", "CO", "persona", "ninguno", False, ["C.C.", "CC", "cédula de ciudadanía", "cédula", "Registraduría"],
    [(r"[0-9]{1,3}(?:\.[0-9]{3}){1,3}", True), (r"[0-9]{6,10}", True)],
    lambda n: result() if _fm(r"[0-9]{6,10}", n) else result(["Deben ser de 6 a 10 dígitos."]),
    decode=lambda n: {"entity": "persona", "holderType": "Persona física",
                      "notes": ["La cédula no codifica datos; el NIT de una persona es su cédula + DV."]},
)


def co_nit_dv(body: str) -> str:
    w = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71]
    s = 0
    r = body[::-1]
    for i in range(min(len(r), len(w))):
        s += int(r[i]) * w[i]
    return "01987654321"[s % 11]


def _thousands(s: str) -> str:
    return re.sub(r"\B(?=([0-9]{3})+(?![0-9]))", ".", s, flags=re.ASCII)


def _co_nit_validate(n: str):
    if not _fm(r"[0-9]{8,16}", n):
        return result(["Deben ser de 8 a 16 dígitos (incluido el DV)."])
    return with_checksum([], co_nit_dv(n[:-1]) == n[-1], True)


def _co_nit_decode(n: str):
    corp = n.startswith("8") or n.startswith("9")
    return clean({
        "entity": "empresa" if corp else None,
        "holderType": "Persona jurídica (NIT 8xx/9xx)" if corp else "Persona natural o jurídica",
        "embedded": None if corp else [{"code": "CO_CC", "value": n[:-1]}],
    })


CO_NIT = IdDef(
    "CO_NIT", "CO", "ambos", "verificado", True, ["NIT", "Número de Identificación Tributaria", "DIAN", "RUT"],
    [(r"[0-9]{3}\.?[0-9]{3}\.?[0-9]{3}-[0-9]", False), (r"[0-9]{7,15}-?[0-9]", True)],
    _co_nit_validate,
    decode=_co_nit_decode,
    format=lambda n: f"{_thousands(n[:-1])}-{js_char(n, -1)}",
)

# ───────────────────────────── Venezuela ─────────────────────────────

VE_RIF_TYPES = {
    "V": (4, "Persona natural venezolana", "persona"), "E": (8, "Persona natural extranjera", "persona"),
    "J": (12, "Persona jurídica", "empresa"), "P": (16, "Pasaporte", "persona"), "G": (20, "Gobierno", "empresa"),
}

VE_CEDULA = IdDef(
    "VE_CEDULA", "VE", "persona", "ninguno", False, ["C.I.", "cédula", "cédula de identidad", "SAIME"],
    [(r"[VE]-?[0-9]{1,2}\.?[0-9]{3}\.?[0-9]{3}", False)],
    lambda n: result() if _fm(r"[VE][0-9]{6,8}", n) else result(["Estructura inválida (V o E + 6 a 8 dígitos)."]),
    decode=lambda n: {"entity": "persona", "holderType": "Venezolano" if n[0] == "V" else "Extranjero residente"},
    format=lambda n: f"{js_char(n, 0)}-{n[1:]}",
)


def _ve_rif_validate(n: str):
    if not _fm(r"[VEJPG][0-9]{9}", n):
        return result(["Estructura inválida (letra + 9 dígitos)."])
    s = VE_RIF_TYPES[n[0]][0] + weighted_sum(n[1:9], [3, 2, 7, 6, 5, 4, 3, 2])
    return with_checksum([], "00987654321"[s % 11] == n[9], True)


def _ve_rif_decode(n: str):
    _, holder, entity = VE_RIF_TYPES[n[0]]
    emb = [{"code": "VE_CEDULA", "value": n[0] + re.sub(r"^0+", "", n[1:9])}] \
        if entity == "persona" and n[0] != "P" else None
    return clean({"entity": entity, "holderType": holder, "embedded": emb})


VE_RIF = IdDef(
    "VE_RIF", "VE", "ambos", "verificado", True, ["RIF", "Registro de Información Fiscal", "SENIAT"],
    [(r"[VEJPG]-?[0-9]{8}-?[0-9]", False)],
    _ve_rif_validate,
    decode=_ve_rif_decode,
    format=lambda n: f"{js_char(n, 0)}-{n[1:9]}-{js_char(n, 9)}",
)

# ───────────────────────────── Ecuador ─────────────────────────────

EC_PROV = ["", "Azuay", "Bolívar", "Cañar", "Carchi", "Cotopaxi", "Chimborazo", "El Oro", "Esmeraldas", "Guayas",
           "Imbabura", "Loja", "Los Ríos", "Manabí", "Morona Santiago", "Napo", "Pastaza", "Pichincha", "Tungurahua",
           "Zamora Chinchipe", "Galápagos", "Sucumbíos", "Orellana", "Santo Domingo de los Tsáchilas", "Santa Elena"]


def _ec_prov_ok(p: str) -> bool:
    return ("01" <= p <= "24") or p in ("30", "50")


def _ec_prov_name(p: str):
    if p == "30":
        return "Registrado en el exterior"
    if p == "50":
        return "Código especial"
    return at(EC_PROV, int(p))


def _ec_ci_checksum(n: str) -> int:
    s = 0
    for i, ch in enumerate(n):
        v = (2 if i % 2 == 0 else 1) * int(ch)
        if v > 9:
            v -= 9
        s += v
    return s % 10


def _ec_cedula_validate(n: str):
    if not _fm(r"[0-9]{10}", n):
        return result(["Deben ser 10 dígitos."])
    if not _ec_prov_ok(n[:2]):
        return result(["La provincia (dígitos 1-2) no existe."])
    if n[2] > "6":
        return result(["El tercer dígito no corresponde a una persona natural."])
    return with_checksum([], _ec_ci_checksum(n) == 0, True)


EC_CEDULA = IdDef(
    "EC_CEDULA", "EC", "persona", "verificado", True,
    ["C.I.", "cédula", "cédula de ciudadanía", "cédula de identidad", "Registro Civil"],
    [(r"[0-9]{9}-?[0-9]", True)],
    _ec_cedula_validate,
    decode=lambda n: clean({"entity": "persona", "holderType": "Persona natural", "place": _ec_prov_name(n[:2])}),
)


def _ec_ruc_validate(n: str):
    if not _fm(r"[0-9]{13}", n):
        return result(["Deben ser 13 dígitos."])
    if not _ec_prov_ok(n[:2]):
        return result(["La provincia (dígitos 1-2) no existe."])

    def natural() -> bool:
        return n[-3:] != "000" and _ec_ci_checksum(n[:10]) == 0 and n[2] <= "6"

    def pub() -> bool:
        return n[-4:] != "0000" and weighted_sum(n[:9], [3, 2, 7, 6, 5, 4, 3, 2, 1]) % 11 == 0

    def jur() -> bool:
        return n[-3:] != "000" and weighted_sum(n[:10], [4, 3, 2, 7, 6, 5, 4, 3, 2, 1]) % 11 == 0

    if n[2] < "6":
        ok = natural()
    elif n[2] == "6":
        ok = pub() or natural()
    elif n[2] == "9":
        ok = pub() or jur()
    else:
        return result(["El tercer dígito no corresponde a ningún tipo de contribuyente."])
    return with_checksum([], ok, True)


def _ec_ruc_decode(n: str):
    t = n[2]
    place = _ec_prov_name(n[:2])
    if t < "6":
        return clean({"entity": "persona", "holderType": "Persona natural", "place": place,
                      "embedded": [{"code": "EC_CEDULA", "value": n[:10]}]})
    if t == "6":
        return clean({"entity": "empresa", "holderType": "Entidad pública", "place": place})
    return clean({"entity": "empresa", "holderType": "Sociedad privada", "place": place})


EC_RUC = IdDef(
    "EC_RUC", "EC", "ambos", "verificado", True, ["RUC", "Registro Único de Contribuyentes", "SRI"],
    [(r"[0-9]{13}", True)],
    _ec_ruc_validate,
    decode=_ec_ruc_decode,
)

# ─────────────────────────────── Perú ───────────────────────────────


def _pe_dni_validate(n: str):
    if not _fm(r"[0-9]{8}[0-9A-K]?", n):
        return result(["Deben ser 8 dígitos (más un carácter de verificación opcional)."])
    if len(n) == 8:
        return result()
    c = weighted_sum(n[:8], [3, 2, 7, 6, 5, 4, 3, 2]) % 11
    return with_checksum([], n[8] in ("65432110987"[c] + "KJIHGFEDCBA"[c]), True)


PE_DNI = IdDef(
    "PE_DNI", "PE", "persona", "verificado", True, ["DNI", "Documento Nacional de Identidad", "RENIEC"],
    [(r"[0-9]{8}(?:-?[0-9A-K])?", True)],
    _pe_dni_validate,
    decode=lambda n: {"entity": "persona", "holderType": "Persona natural"},
)


def _pe_ruc_validate(n: str):
    if not _fm(r"[0-9]{11}", n):
        return result(["Deben ser 11 dígitos."])
    if n[:2] not in ("10", "15", "17", "20"):
        return result(["El prefijo debe ser 10, 15, 17 o 20."])
    s = weighted_sum(n, [5, 4, 3, 2, 7, 6, 5, 4, 3, 2])
    return with_checksum([], str((11 - s % 11) % 10) == n[10], True)


def _pe_ruc_decode(n: str):
    if n.startswith("10"):
        return {"entity": "persona", "holderType": "Persona natural con negocio",
                "embedded": [{"code": "PE_DNI", "value": n[2:10]}]}
    if n.startswith("20"):
        return {"entity": "empresa", "holderType": "Persona jurídica"}
    return {"entity": "persona", "holderType": "Persona natural (extranjero o sin DNI)"}


PE_RUC = IdDef(
    "PE_RUC", "PE", "ambos", "verificado", True, ["RUC", "Registro Único de Contribuyentes", "SUNAT"],
    [(r"(?:10|15|17|20)[0-9]{9}", True)],
    _pe_ruc_validate,
    decode=_pe_ruc_decode,
)

# ─────────────────────────────── Bolivia ───────────────────────────────

BO_EXT = {"LP": "La Paz", "CB": "Cochabamba", "SC": "Santa Cruz", "OR": "Oruro", "PT": "Potosí", "CH": "Chuquisaca",
          "TJ": "Tarija", "BN": "Beni", "PD": "Pando", "PA": "Pando", "BE": "Beni", "CBBA": "Cochabamba"}


def _bo_ci_decode(n: str):
    m = re.search(r"(LP|CBBA|CB|SC|OR|PT|CH|TJ|BN|BE|PD|PA)$", n)
    ext = m.group(1) if m else None
    return clean({"entity": "persona", "holderType": "Persona natural",
                  "place": f"Expedido en {BO_EXT[ext]}" if ext else None})


BO_CI = IdDef(
    "BO_CI", "BO", "persona", "ninguno", False, ["C.I.", "CI", "cédula de identidad", "SEGIP"],
    [(r"[0-9]{5,9}(?:-[0-9][A-Z])? ?(?:LP|CB|CBBA|SC|OR|PT|CH|TJ|BN|BE|PD|PA)\.?", False), (r"[0-9]{5,9}", True)],
    lambda n: result() if _fm(r"[0-9]{5,9}(-[0-9][A-Z])?(LP|CB|CBBA|SC|OR|PT|CH|TJ|BN|BE|PD|PA)?", n)
    else result(["Estructura inválida (número + extensión del departamento, p. ej. 1234567 LP)."]),
    normalize=lambda r: re.sub(r"[\s.]", "", r.upper()),
    decode=_bo_ci_decode,
)

BO_NIT = IdDef(
    "BO_NIT", "BO", "ambos", "ninguno", False,
    ["NIT", "Número de Identificación Tributaria", "SIN", "Impuestos Nacionales"],
    [(r"[0-9]{7,12}", True)],
    lambda n: result() if _fm(r"[0-9]{7,12}", n) else result(["Deben ser de 7 a 12 dígitos."]),
    decode=lambda n: {"notes": ["El NIT de personas suele derivar de su CI; el de empresas es secuencial."]},
)

# ─────────────────────────────── Chile ───────────────────────────────


def cl_rut_dv(body: str) -> str:
    s = 0
    for i, ch in enumerate(reversed(body)):
        s += int(ch) * (4 + (5 - i) % 6)
    return "0123456789K"[s % 11]


def _cl_rut_validate(n: str):
    if not _fm(r"[0-9]{7,8}[0-9K]", n):
        return result(["Estructura inválida (7-8 dígitos + DV)."])
    return with_checksum([], cl_rut_dv(n[:-1]) == n[-1], True)


def _cl_rut_decode(n: str):
    if int(n[:-1]) >= 50_000_000:
        return {"entity": "empresa", "holderType": "Persona jurídica (RUT ≥ 50 millones, heurística)"}
    return {"entity": "persona", "holderType": "Persona natural (RUT < 50 millones, heurística)",
            "notes": ["El RUT de personas es su RUN; aproximadamente crece con el año de inscripción."]}


CL_RUT = IdDef(
    "CL_RUT", "CL", "ambos", "verificado", True, ["RUT", "RUN", "Rol Único Tributario", "Rol Único Nacional", "SII"],
    [(r"[0-9]{1,2}\.?[0-9]{3}\.?[0-9]{3}-[0-9K]", False)],
    _cl_rut_validate,
    normalize=lambda r: re.sub(r"^CL", "", default_normalize(r)),
    decode=_cl_rut_decode,
    format=lambda n: f"{_thousands(n[:-1])}-{js_char(n, -1)}",
)

# ───────────────────────────── Argentina ─────────────────────────────

AR_DNI = IdDef(
    "AR_DNI", "AR", "persona", "ninguno", False, ["DNI", "D.N.I.", "Documento Nacional de Identidad", "RENAPER"],
    [(r"[0-9]{1,2}\.[0-9]{3}\.[0-9]{3}", True), (r"[0-9]{7,8}", True)],
    lambda n: result() if _fm(r"[0-9]{7,8}", n) else result(["Deben ser 7 u 8 dígitos."]),
    decode=lambda n: {"entity": "persona", "holderType": "Persona humana"},
)

AR_CUIT_TYPES = {
    "20": ("Persona humana (masculino)", "persona", "M"), "27": ("Persona humana (femenino)", "persona", "F"),
    "23": ("Persona humana (prefijo de desempate)", "persona", None),
    "24": ("Persona humana (prefijo de desempate)", "persona", None),
    "30": ("Persona jurídica", "empresa", None), "33": ("Persona jurídica (prefijo de desempate)", "empresa", None),
    "34": ("Persona jurídica (prefijo de desempate)", "empresa", None),
    "50": ("Uso internacional", "empresa", None), "51": ("Uso internacional", "empresa", None),
    "55": ("Uso internacional", "empresa", None),
}


def _ar_cuit_validate(n: str):
    if not _fm(r"[0-9]{11}", n):
        return result(["Deben ser 11 dígitos."])
    if n[:2] not in AR_CUIT_TYPES:
        return result(["El prefijo no corresponde a ningún tipo de contribuyente."])
    c = weighted_sum(n, [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]) % 11
    return with_checksum([], "012345678990"[11 - c] == n[10], True)


def _ar_cuit_decode(n: str):
    holder, entity, sex = AR_CUIT_TYPES[n[:2]]
    return clean({"entity": entity, "holderType": holder, "sex": sex,
                  "embedded": [{"code": "AR_DNI", "value": re.sub(r"^0", "", n[2:10])}] if entity == "persona"
                  else None})


AR_CUIT = IdDef(
    "AR_CUIT", "AR", "ambos", "verificado", True,
    ["CUIT", "CUIL", "CDI", "Clave Única de Identificación Tributaria", "AFIP", "ARCA"],
    [(r"[0-9]{2}-[0-9]{7,8}-[0-9]", False), (r"(?:20|23|24|27|30|33|34)[0-9]{9}", True)],
    _ar_cuit_validate,
    decode=_ar_cuit_decode,
    format=lambda n: f"{n[:2]}-{n[2:10]}-{js_char(n, 10)}",
)

# ───────────────────────────── Uruguay ─────────────────────────────


def _uy_ci_validate(n: str):
    if not _fm(r"[0-9]{8}", n):
        return result(["Deben ser 7 dígitos + verificador."])
    s = weighted_sum(n[:7], [2, 9, 8, 7, 6, 3, 4])
    return with_checksum([], str((10 - s % 10) % 10) == n[7], False)


UY_CI = IdDef(
    "UY_CI", "UY", "persona", "documentado", False, ["C.I.", "CI", "cédula", "cédula de identidad", "DNIC"],
    [(r"[0-9]\.?[0-9]{3}\.?[0-9]{3}-[0-9]", False), (r"[0-9]{6,7}-?[0-9]", True)],
    _uy_ci_validate,
    normalize=lambda r: default_normalize(r).rjust(8, "0"),
    decode=lambda n: {"entity": "persona", "holderType": "Persona física"},
    format=lambda n: f"{js_char(n, 0)}.{n[1:4]}.{n[4:7]}-{js_char(n, 7)}",
)


def _uy_rut_validate(n: str):
    if not _fm(r"[0-9]{12}", n):
        return result(["Deben ser 12 dígitos."])
    errors: List[str] = []
    if n[:2] < "01" or n[:2] > "22":
        errors.append("Los dígitos 1-2 deben estar entre 01 y 22.")
    if n[2:8] == "000000":
        errors.append("Los dígitos 3-8 no pueden ser ceros.")
    if n[8:11] != "001":
        errors.append("Los dígitos 9-11 deben ser 001.")
    s = weighted_sum(n, [4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return with_checksum(errors, str((-s) % 11) == n[11], True)


UY_RUT = IdDef(
    "UY_RUT", "UY", "empresa", "verificado", True, ["RUT", "Registro Único Tributario", "DGI"],
    [(r"[0-9]{12}", True), (r"[0-9]{2}[ -]?[0-9]{6}[ -]?[0-9]{3}[ -]?[0-9]", True)],
    _uy_rut_validate,
    normalize=lambda r: re.sub(r"^UY", "", default_normalize(r)),
    decode=lambda n: {"entity": "empresa", "holderType": "Contribuyente (empresa o persona con actividad)"},
)

# ───────────────────────────── Paraguay ─────────────────────────────


def py_dv(body: str) -> str:
    s = 0
    for i, ch in enumerate(reversed(body)):
        s += (i + 2) * int(ch)
    return str(((-s) % 11) % 10)


PY_CI = IdDef(
    "PY_CI", "PY", "persona", "ninguno", False, ["C.I.", "CI", "cédula", "cédula de identidad", "C.I.C."],
    [(r"[0-9]{1,2}\.?[0-9]{3}\.?[0-9]{3}", True)],
    lambda n: result() if _fm(r"[0-9]{5,8}", n) else result(["Deben ser de 5 a 8 dígitos."]),
    decode=lambda n: {"entity": "persona", "holderType": "Persona física"},
)


def _py_ruc_validate(n: str):
    if not _fm(r"[0-9]{2,9}", n):
        return result(["Estructura inválida."])
    return with_checksum([], py_dv(n[:-1]) == n[-1], True)


def _py_ruc_decode(n: str):
    if n.startswith("80"):
        return {"entity": "empresa", "holderType": "Persona jurídica (prefijo 80)"}
    return {"entity": "persona", "holderType": "Persona física", "embedded": [{"code": "PY_CI", "value": n[:-1]}]}


PY_RUC = IdDef(
    "PY_RUC", "PY", "ambos", "verificado", True, ["RUC", "Registro Único de Contribuyentes", "SET", "DNIT"],
    [(r"[0-9]{5,8}-[0-9]", True)],
    _py_ruc_validate,
    decode=_py_ruc_decode,
    format=lambda n: f"{n[:-1]}-{js_char(n, -1)}",
)

# ─────────────────────────────── Brasil ───────────────────────────────

BR_REGIONS = ["RS", "DF, GO, MS, MT, TO", "AC, AM, AP, PA, RO, RR", "CE, MA, PI", "AL, PB, PE, RN", "BA, SE", "MG",
              "ES, RJ", "SP", "PR, SC"]


def br_cpf_dv(n: str) -> str:
    d1 = sum((10 - i) * int(n[i]) for i in range(9))
    d1 = ((11 - d1) % 11) % 10
    d2 = sum((11 - i) * int(n[i]) for i in range(9))
    d2 = ((11 - (d2 + 2 * d1)) % 11) % 10
    return f"{d1}{d2}"


def _br_cpf_validate(n: str):
    if not _fm(r"[0-9]{11}", n) or _fm(r"0+", n):
        return result(["Deben ser 11 dígitos."])
    errors = ["Secuencia repetida: no es un CPF asignado."] if _fm(r"([0-9])\1{10}", n) else []
    return with_checksum(errors, br_cpf_dv(n) == n[9:], True)


BR_CPF = IdDef(
    "BR_CPF", "BR", "persona", "verificado", True, ["CPF", "Cadastro de Pessoas Físicas", "Receita Federal"],
    [(r"[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}", False), (r"[0-9]{11}", True)],
    _br_cpf_validate,
    decode=lambda n: {"entity": "persona", "holderType": "Pessoa física",
                      "place": f"Región fiscal de emisión: {at(BR_REGIONS, int(n[8]))}"},
    format=lambda n: f"{n[:3]}.{n[3:6]}.{n[6:9]}-{n[9:]}",
)


def br_cnpj_dv(n: str) -> str:
    v = [ord(c) - 48 for c in n[:12]]
    w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    d1 = ((11 - sum(x * w1[i] for i, x in enumerate(v))) % 11) % 10
    v.append(d1)
    w2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    d2 = ((11 - sum(x * w2[i] for i, x in enumerate(v))) % 11) % 10
    return f"{d1}{d2}"


def _br_cnpj_validate(n: str):
    if not _fm(r"[0-9A-Z]{12}[0-9]{2}", n) or n.startswith("000000000000"):
        return result(["Deben ser 14 caracteres (12 alfanuméricos + 2 dígitos verificadores)."])
    return with_checksum([], br_cnpj_dv(n) == n[12:], True)


def _br_cnpj_decode(n: str):
    notes = ["Establecimiento 0001: matriz." if n[8:12] == "0001"
             else f"Establecimiento {n[8:12]}: filial de la raíz {n[:8]}."]
    if re.search(r"[A-Z]", n):
        notes.append("CNPJ alfanumérico (formato vigente desde julio de 2026).")
    return {"entity": "empresa", "holderType": "Pessoa jurídica",
            "extra": {"raiz": n[:8], "estabelecimento": n[8:12]}, "notes": notes}


BR_CNPJ = IdDef(
    "BR_CNPJ", "BR", "empresa", "verificado", True,
    ["CNPJ", "Cadastro Nacional da Pessoa Jurídica", "Receita Federal"],
    [(r"[0-9A-Z]{2}\.[0-9A-Z]{3}\.[0-9A-Z]{3}/[0-9A-Z]{4}-[0-9]{2}", False), (r"[0-9]{14}", True)],
    _br_cnpj_validate,
    decode=_br_cnpj_decode,
    format=lambda n: f"{n[:2]}.{n[2:5]}.{n[5:8]}/{n[8:12]}-{n[12:]}",
)

AMERICAS: List[IdDef] = [
    MX_RFC_PF, MX_RFC_PM, MX_CURP, US_SSN, US_ITIN, US_EIN, CA_SIN, CA_BN, GT_NIT, GT_CUI, SV_DUI, SV_NIT,
    HN_DNI, HN_RTN, NI_CEDULA, NI_RUC_PJ, CR_CEDULA, CR_CEDULA_JURIDICA, CR_DIMEX, PA_CEDULA, PA_RUC,
    DO_CEDULA, DO_RNC, CO_CC, CO_NIT, VE_CEDULA, VE_RIF, EC_CEDULA, EC_RUC, PE_DNI, PE_RUC, BO_CI, BO_NIT,
    CL_RUT, AR_DNI, AR_CUIT, UY_CI, UY_RUT, PY_CI, PY_RUC, BR_CPF, BR_CNPJ,
]

