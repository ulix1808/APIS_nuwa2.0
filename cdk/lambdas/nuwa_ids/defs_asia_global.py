"""Identificadores de Asia, Oceanía e internacionales (port de lib/ids/defs/asia-oceania-global.ts)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from ._util import (IdDef, clean, date_from_yy, full_date, gs1_check_digit, icao_check_digit, luhn_valid, mod97,
                    result, verhoeff, weighted_sum, with_checksum)


def _fm(p: str, s: str) -> bool:
    return re.fullmatch(p, s) is not None


# ─────────────────────────────── China ───────────────────────────────

CN_PROV = {
    "11": "Pekín", "12": "Tianjin", "13": "Hebei", "14": "Shanxi", "15": "Mongolia Interior", "21": "Liaoning",
    "22": "Jilin", "23": "Heilongjiang", "31": "Shanghái", "32": "Jiangsu", "33": "Zhejiang", "34": "Anhui",
    "35": "Fujian", "36": "Jiangxi", "37": "Shandong", "41": "Henan", "42": "Hubei", "43": "Hunan",
    "44": "Cantón (Guangdong)", "45": "Guangxi", "46": "Hainan", "50": "Chongqing", "51": "Sichuan", "52": "Guizhou",
    "53": "Yunnan", "54": "Tíbet", "61": "Shaanxi", "62": "Gansu", "63": "Qinghai", "64": "Ningxia", "65": "Xinjiang",
    "71": "Taiwán", "81": "Hong Kong", "82": "Macao", "83": "Residentes de Taiwán",
}


def cn_ric_check(body17: str) -> str:
    s = 0
    for i in range(17):
        s += int(body17[i]) * (2 ** (17 - i) % 11)
    c = (12 - s % 11) % 11
    return "X" if c == 10 else str(c)


def _cn_date(n: str):
    return full_date(int(n[6:10]), int(n[10:12]), int(n[12:14]), "nacimiento")


def _cn_ric_validate(n: str):
    if not _fm(r"[0-9]{17}[0-9X]", n):
        return result(["Deben ser 17 dígitos + verificador (dígito o X)."])
    errors: List[str] = []
    if n[:2] not in CN_PROV:
        errors.append("La provincia (dígitos 1-2) no existe.")
    if not _cn_date(n):
        errors.append("La fecha de nacimiento no existe.")
    return with_checksum(errors, cn_ric_check(n[:17]) == n[17], True)


CN_RIC = IdDef(
    "CN_RIC", "CN", "persona", "verificado", True,
    ["身份证", "居民身份证", "Resident Identity Card", "ID card", "cédula china"],
    [(r"[1-8][0-9]{16}[0-9X]", False)],
    _cn_ric_validate,
    decode=lambda n: clean({
        "entity": "persona", "holderType": "Persona física", "date": _cn_date(n),
        "sex": "M" if int(n[16]) % 2 == 1 else "F", "place": f"{CN_PROV.get(n[:2]) or '¿?'} (región {n[:6]})",
    }),
)

USCC_ALPHA = "0123456789ABCDEFGHJKLMNPQRTUWXY"
USCC_REG = {"1": "Organismos de gobierno", "5": "Organizaciones sociales (asuntos civiles)",
            "9": "Empresas (regulación de mercado)", "Y": "Otros"}
USCC_TYPE_9 = {"1": "Empresa", "2": "Negocio individual (个体工商户)", "3": "Cooperativa agrícola"}


def _cn_uscc_validate(n: str):
    if not re.match(r"[0-9]{8}", n) and not re.match(r"[0-9A-Y][0-9A-Y][0-9]{6}", n):
        return result(["Estructura inválida."])
    if len(n) != 18 or any(c not in USCC_ALPHA for c in n):
        return result(["Deben ser 18 caracteres del alfabeto USCC."])
    w = [1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28]
    s = sum(USCC_ALPHA.find(n[i]) * w[i] for i in range(17))
    return with_checksum([], USCC_ALPHA[(31 - s) % 31] == n[17], True)


def _cn_uscc_holder(n: str) -> str:
    if n[0] == "9":
        return USCC_TYPE_9.get(n[1]) or "Entidad registrada"
    return USCC_REG.get(n[0]) or "Entidad registrada"


CN_USCC = IdDef(
    "CN_USCC", "CN", "empresa", "verificado", True,
    ["统一社会信用代码", "Unified Social Credit Code", "USCC", "código de crédito social"],
    [(r"[0-9A-HJ-NPQRTUWXY]{2}[0-9]{6}[0-9A-HJ-NPQRTUWXY]{10}", False)],
    _cn_uscc_validate,
    decode=lambda n: {
        "entity": "empresa", "holderType": _cn_uscc_holder(n),
        "place": f"{CN_PROV.get(n[2:4]) or '¿?'} (región {n[2:8]})",
        "extra": {"codigoOrganizacion": n[8:17]},
    },
)

# ─────────────────────────────── India ───────────────────────────────

PAN_TYPES = {
    "P": ("Persona física", "persona"), "C": ("Sociedad (Company)", "empresa"),
    "H": ("Familia hindú indivisa (HUF)", "empresa"), "F": ("Firma / LLP", "empresa"),
    "A": ("Asociación de personas (AOP)", "empresa"), "T": ("Fideicomiso", "empresa"),
    "B": ("Cuerpo de individuos (BOI)", "empresa"), "L": ("Autoridad local", "empresa"),
    "J": ("Persona jurídica artificial", "empresa"), "G": ("Gobierno", "empresa"),
    "K": ("Krish (fideicomiso)", "empresa"),
}


def _in_pan_validate(n: str):
    if not _fm(r"[A-Z]{5}[0-9]{4}[A-Z]", n):
        return result(["Estructura inválida (5 letras + 4 dígitos + letra)."])
    if n[3] not in PAN_TYPES:
        return result(["La 4.ª letra no corresponde a un tipo de titular."])
    if n[5:9] == "0000":
        return result(["Los dígitos no pueden ser 0000."])
    return result()


def _in_pan_decode(n: str):
    holder, entity = PAN_TYPES[n[3]]
    note = f"La 5.ª letra ({n[4]}) es la inicial del apellido." if entity == "persona" \
        else f"La 5.ª letra ({n[4]}) es la inicial del nombre de la entidad."
    return {"entity": entity, "holderType": holder, "nameKey": n[4], "notes": [note]}


IN_PAN = IdDef(
    "IN_PAN", "IN", "ambos", "ninguno", False, ["PAN", "Permanent Account Number", "Income Tax"],
    [(r"[A-Z]{3}[ABCFGHJKLPT][A-Z][0-9]{4}[A-Z]", False)],
    _in_pan_validate,
    decode=_in_pan_decode,
)

IN_STATES = {
    "01": "Jammu y Cachemira", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand",
    "06": "Haryana", "07": "Delhi", "08": "Rajastán", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim",
    "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya",
    "18": "Assam", "19": "Bengala Occidental", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh",
    "23": "Madhya Pradesh", "24": "Gujarat", "25": "Daman y Diu", "26": "Dadra y Nagar Haveli", "27": "Maharashtra",
    "28": "Andhra Pradesh", "29": "Karnataka", "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu",
    "34": "Puducherry", "35": "Islas Andamán y Nicobar", "36": "Telangana", "37": "Andhra Pradesh (nuevo)",
    "38": "Ladakh", "97": "Otro territorio", "99": "Jurisdicción central",
}


def _in_gstin_validate(n: str):
    if not _fm(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", n):
        return result(["Estructura inválida (estado + PAN + entidad + Z + verificador)."])
    errors: List[str] = []
    if n[:2] not in IN_STATES:
        errors.append("El código de estado no existe.")
    if n[5] not in PAN_TYPES:
        errors.append("El PAN contenido no es válido.")
    return with_checksum(errors, luhn_valid(n, "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"), True)


def _in_gstin_decode(n: str):
    holder, entity = PAN_TYPES.get(n[5], ("¿?", None))
    return clean({"entity": entity, "holderType": holder, "place": IN_STATES.get(n[:2]),
                  "embedded": [{"code": "IN_PAN", "value": n[2:12]}], "extra": {"registroEnEstado": n[12]}})


IN_GSTIN = IdDef(
    "IN_GSTIN", "IN", "ambos", "verificado", True, ["GSTIN", "GST", "Goods and Services Tax"],
    [(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", False)],
    _in_gstin_validate,
    decode=_in_gstin_decode,
)


def _in_aadhaar_validate(n: str):
    if not _fm(r"[2-9][0-9]{11}", n):
        return result(["Deben ser 12 dígitos y no empezar con 0 ni 1."])
    if n == n[::-1]:
        return result(["Un Aadhaar no puede ser palíndromo."])
    return with_checksum([], verhoeff(n) == 0, True)


IN_AADHAAR = IdDef(
    "IN_AADHAAR", "IN", "persona", "verificado", True, ["Aadhaar", "UIDAI", "UID"],
    [(r"[2-9][0-9]{3} ?[0-9]{4} ?[0-9]{4}", True)],
    _in_aadhaar_validate,
    decode=lambda n: {"entity": "persona", "holderType": "Persona física",
                      "notes": ["Dato sensible: no codifica información del titular."]},
    format=lambda n: f"{n[:4]} {n[4:8]} {n[8:]}",
)

# ─────────────────────────────── Japón ───────────────────────────────


def _jp_cn_validate(n: str):
    if not _fm(r"[0-9]{13}", n):
        return result(["Deben ser 13 dígitos."])
    body = n[1:][::-1]
    s = weighted_sum(body, [1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2]) % 9
    return with_checksum([], str(9 - s) == n[0], True)


JP_CN = IdDef(
    "JP_CN", "JP", "empresa", "verificado", True, ["法人番号", "Corporate Number", "houjin bangou"],
    [(r"[1-9][0-9]{12}", True)],
    _jp_cn_validate,
    decode=lambda n: {"entity": "empresa", "holderType": "Persona jurídica",
                      "notes": ["Se consulta gratis en houjin-bangou.nta.go.jp."]},
)

# ──────────────────────────── Corea del Sur ────────────────────────────


def _kr_brn_validate(n: str):
    if not _fm(r"[0-9]{10}", n):
        return result(["Deben ser 10 dígitos."])
    if n[:3] < "101" or n[3:5] == "00" or n[5:9] == "0000":
        return result(["Oficina, tipo o serie no asignables."])
    w = [1, 3, 7, 1, 3, 7, 1, 3, 5]
    s = sum(int(n[i]) * w[i] for i in range(9))
    s += (int(n[8]) * 5) // 10
    return with_checksum([], str((10 - s % 10) % 10) == n[9], False)


def _kr_brn_decode(n: str):
    t = int(n[3:5])
    corp = t in (81, 82, 83, 84, 85, 86, 87, 88)
    if corp:
        holder = "Persona jurídica sin fines de lucro" if t == 82 else "Sociedad extranjera" if t == 84 \
            else "Sucursal de sociedad" if t == 85 else "Sociedad con fines de lucro"
    else:
        holder = "Negocio de persona física (heurística)"
    return {"entity": "empresa" if corp else "persona", "holderType": holder, "place": f"Oficina fiscal {n[:3]}"}


KR_BRN = IdDef(
    "KR_BRN", "KR", "ambos", "documentado", False, ["사업자등록번호", "Business Registration Number", "BRN"],
    [(r"[0-9]{3}-[0-9]{2}-[0-9]{5}", False), (r"[0-9]{10}", True)],
    _kr_brn_validate,
    decode=_kr_brn_decode,
    format=lambda n: f"{n[:3]}-{n[3:5]}-{n[5:]}",
)


def _kr_date(n: str):
    c = n[6]
    base = 1900 if c in "1256" else 2000 if c in "3478" else 1800
    return full_date(base + int(n[:2]), int(n[2:4]), int(n[4:6]), "nacimiento")


def _kr_rrn_validate(n: str):
    if not _fm(r"[0-9]{13}", n):
        return result(["Deben ser 13 dígitos."])
    if not _kr_date(n):
        return result(["La fecha de nacimiento no existe."])
    s = weighted_sum(n, [2, 3, 4, 5, 6, 7, 8, 9, 2, 3, 4, 5])
    return with_checksum([], str((11 - s % 11) % 10) == n[12], False, [],
                         "dígito verificador (los RRN emitidos desde octubre de 2020 ya no lo usan)")


KR_RRN = IdDef(
    "KR_RRN", "KR", "persona", "verificado", False, ["주민등록번호", "Resident Registration Number", "RRN"],
    [(r"[0-9]{6}-[0-9]{7}", False), (r"[0-9]{13}", True)],
    _kr_rrn_validate,
    decode=lambda n: clean({
        "entity": "persona", "sex": "M" if n[6] in "13579" else "F", "date": _kr_date(n),
        "holderType": "Extranjero residente" if n[6] in "5678" else "Ciudadano coreano",
    }),
    format=lambda n: f"{n[:6]}-{n[6:]}",
)

# ────────────────────────────── Australia ──────────────────────────────


def au_acn_check(n: str) -> str:
    s = sum(int(n[i]) * (8 - i) for i in range(8))
    return str((10 - s % 10) % 10)


def _au_abn_validate(n: str):
    if not _fm(r"[0-9]{11}", n):
        return result(["Deben ser 11 dígitos."])
    w = [10, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19]
    s = sum((int(n[i]) - (1 if i == 0 else 0)) * w[i] for i in range(11))
    return with_checksum([], s % 89 == 0, True)


def _au_abn_decode(n: str):
    acn = n[2:]
    is_co = au_acn_check(acn) == acn[8]
    return clean({
        "holderType": "Probable sociedad (los últimos 9 dígitos forman un ACN válido)" if is_co
        else "Persona, fideicomiso o sociedad",
        "embedded": [{"code": "AU_ACN", "value": acn}] if is_co else None,
    })


AU_ABN = IdDef(
    "AU_ABN", "AU", "ambos", "verificado", True, ["ABN", "Australian Business Number"],
    [(r"[0-9]{2} ?[0-9]{3} ?[0-9]{3} ?[0-9]{3}", True)],
    _au_abn_validate,
    decode=_au_abn_decode,
    format=lambda n: f"{n[:2]} {n[2:5]} {n[5:8]} {n[8:]}",
)

AU_ACN = IdDef(
    "AU_ACN", "AU", "empresa", "verificado", True, ["ACN", "Australian Company Number", "ASIC", "ARBN"],
    [(r"[0-9]{3} ?[0-9]{3} ?[0-9]{3}", True)],
    lambda n: with_checksum([], au_acn_check(n) == n[8], True) if _fm(r"[0-9]{9}", n)
    else result(["Deben ser 9 dígitos."]),
    decode=lambda n: {"entity": "empresa", "holderType": "Sociedad registrada ante ASIC"},
    format=lambda n: f"{n[:3]} {n[3:6]} {n[6:]}",
)

AU_TFN = IdDef(
    "AU_TFN", "AU", "ambos", "verificado", True, ["TFN", "Tax File Number"],
    [(r"[0-9]{3} ?[0-9]{3} ?[0-9]{2,3}", True)],
    lambda n: with_checksum([], weighted_sum(n, [1, 4, 3, 7, 5, 8, 6, 9, 10]) % 11 == 0, True)
    if _fm(r"[0-9]{8,9}", n) else result(["Deben ser 8 o 9 dígitos."]),
    decode=lambda n: {"notes": ["Dato fiscal confidencial; lo tienen personas y entidades."]},
)

# ──────────────────────────── Nueva Zelanda ────────────────────────────


def nz_ird_check(body: str) -> str:
    b = body.rjust(8, "0")
    s = (-weighted_sum(b, [3, 2, 7, 6, 5, 4, 3, 2])) % 11
    if s != 10:
        return str(s)
    s = (-weighted_sum(b, [7, 4, 3, 2, 5, 2, 7, 6])) % 11
    return str(s)


def _nz_ird_validate(n: str):
    if not _fm(r"[0-9]{8,9}", n):
        return result(["Deben ser 8 o 9 dígitos."])
    if not (10_000_000 < int(n) < 150_000_000):
        return result(["Fuera del rango asignado."])
    return with_checksum([], nz_ird_check(n[:-1]) == n[-1], True)


NZ_IRD = IdDef(
    "NZ_IRD", "NZ", "ambos", "verificado", True, ["IRD", "IRD number", "Inland Revenue", "GST number"],
    [(r"[0-9]{2,3}-?[0-9]{3}-?[0-9]{3}", True)],
    _nz_ird_validate,
    normalize=lambda r: re.sub(r"^NZ", "", re.sub(r"[\s\-]", "", r.upper())),
    decode=lambda n: {"notes": ["Lo tienen personas y entidades; el número GST suele ser el mismo IRD."]},
)

NZ_NZBN = IdDef(
    "NZ_NZBN", "NZ", "empresa", "documentado", True, ["NZBN", "New Zealand Business Number", "Companies Office"],
    [(r"94[0-9]{11}", False)],
    lambda n: with_checksum([], gs1_check_digit(n[:12]) == n[12], True) if _fm(r"94[0-9]{11}", n)
    else result(["Deben ser 13 dígitos y empezar con 94."]),
    decode=lambda n: {"entity": "empresa", "holderType": "Empresa u organización",
                      "notes": ["Es un GLN de GS1: el verificador es el estándar GS1."]},
)

# ─────────────────────────── Internacionales ───────────────────────────


def _lei_validate(n: str):
    if not _fm(r"[0-9A-Z]{18}[0-9]{2}", n):
        return result(["Deben ser 18 caracteres alfanuméricos + 2 dígitos."])
    if not re.search(r"[0-9]", n[:18]) or not re.search(r"[A-Z]", n[:18]):
        # Los LEI reales casi siempre mezclan letras y dígitos; no invalida, solo baja confianza.
        return with_checksum([], mod97(n) == 1, True, ["Sin mezcla de letras y dígitos: poco común en un LEI."])
    return with_checksum([], mod97(n) == 1, True)


LEI = IdDef(
    "LEI", "INT", "empresa", "verificado", True, ["LEI", "Legal Entity Identifier", "GLEIF"],
    [(r"[0-9A-Z]{18}[0-9]{2}", False)],
    _lei_validate,
    decode=lambda n: {"entity": "empresa", "holderType": "Entidad legal registrada en GLEIF",
                      "extra": {"prefijoLOU": n[:4]},
                      "notes": ["Se consulta gratis en search.gleif.org (nombre, país, matriz)."]},
)


# MRZ: zona legible por máquina (ICAO 9303).

def _mrz_date(s: str, kind: str) -> Optional[Dict[str, Any]]:
    if not _fm(r"[0-9]{6}", s):
        return None
    d = date_from_yy(int(s[:2]), int(s[2:4]), int(s[4:6]), kind)
    if d and kind == "registro" and d["year"] < 2000:
        d["year"] += 100  # fechas de vencimiento: siglo XXI
    return d


def _mrz_sex(c: str) -> str:
    return "M" if c == "M" else "F" if c == "F" else "X"


def _mrz_names(s: str) -> Dict[str, str]:
    parts = re.sub(r"<+$", "", s).split("<<")
    surname = parts[0]
    given = parts[1] if len(parts) > 1 else ""
    return {"apellidos": surname.replace("<", " ").strip(), "nombres": given.replace("<", " ").strip()}


def _strip_lt(s: str) -> str:
    return s.replace("<", "")


def _mrz_td3_validate(n: str):
    if not _fm(r"P[A-Z<][A-Z<]{42}[A-Z0-9<]{44}", n):
        return result(["Deben ser 2 líneas de 44 caracteres."])
    l2 = n[44:]
    errors: List[str] = []
    checks = [(l2[0:9], l2[9], "número de documento"), (l2[13:19], l2[19], "fecha de nacimiento"),
              (l2[21:27], l2[27], "fecha de vencimiento")]
    if l2[42] != "<":
        checks.append((l2[28:42], l2[42], "número personal"))
    for f, c, label in checks:
        if icao_check_digit(f) != c:
            errors.append(f"El verificador de {label} no corresponde.")
    composite = l2[0:10] + l2[13:20] + l2[21:43]
    ok = icao_check_digit(composite) == l2[43]
    if not _mrz_date(l2[13:19], "nacimiento"):
        errors.append("La fecha de nacimiento no existe.")
    return with_checksum(errors, ok and not errors, True, [], "verificador compuesto")


def _mrz_td3_decode(n: str):
    l1, l2 = n[:44], n[44:]
    names = _mrz_names(l1[5:])
    exp = _mrz_date(l2[21:27], "registro")
    venc = f"{exp['year']}-{str(exp['month']).zfill(2)}-{str(exp['day']).zfill(2)}" if exp else ""
    return clean({
        "entity": "persona", "holderType": "Titular de pasaporte", "sex": _mrz_sex(l2[20]),
        "date": _mrz_date(l2[13:19], "nacimiento"),
        "place": f"Emisor {_strip_lt(l1[2:5])}, nacionalidad {_strip_lt(l2[10:13])}",
        "embedded": [{"code": "PASAPORTE", "value": _strip_lt(l2[0:9])}],
        "extra": {**names, "emisor": _strip_lt(l1[2:5]), "nacionalidad": _strip_lt(l2[10:13]),
                  "numero": _strip_lt(l2[0:9]), "vencimiento": venc},
    })


MRZ_TD3 = IdDef(
    "MRZ_TD3", "INT", "persona", "documentado", True, ["pasaporte", "passport", "MRZ"],
    [(r"P[A-Z<][A-Z<]{3}[A-Z<]{39}\s*[A-Z0-9<]{9}[0-9][A-Z<]{3}[0-9]{6}[0-9][MFX<][0-9]{6}[0-9][A-Z0-9<]{14}[0-9<][0-9]",
      False)],
    _mrz_td3_validate,
    normalize=lambda r: re.sub(r"\s", "", r.upper()),
    decode=_mrz_td3_decode,
)


def _mrz_td1_validate(n: str):
    if not _fm(r"[AIC][A-Z<][A-Z0-9<]{88}", n):
        return result(["Deben ser 3 líneas de 30 caracteres."])
    l1, l2 = n[:30], n[30:60]
    errors: List[str] = []
    if icao_check_digit(l1[5:14]) != l1[14] and l1[14] != "<":
        errors.append("El verificador del número de documento no corresponde.")
    if icao_check_digit(l2[0:6]) != l2[6]:
        errors.append("El verificador de la fecha de nacimiento no corresponde.")
    if icao_check_digit(l2[8:14]) != l2[14]:
        errors.append("El verificador de la fecha de vencimiento no corresponde.")
    composite = l1[5:30] + l2[0:7] + l2[8:15] + l2[18:29]
    return with_checksum(errors, icao_check_digit(composite) == l2[29] and not errors, True, [],
                         "verificador compuesto")


def _mrz_td1_decode(n: str):
    l1, l2, l3 = n[:30], n[30:60], n[60:]
    return clean({
        "entity": "persona", "holderType": "Titular de documento de identidad", "sex": _mrz_sex(l2[7]),
        "date": _mrz_date(l2[0:6], "nacimiento"),
        "place": f"Emisor {_strip_lt(l1[2:5])}, nacionalidad {_strip_lt(l2[15:18])}",
        "extra": {**_mrz_names(l3), "emisor": _strip_lt(l1[2:5]), "numero": _strip_lt(l1[5:14]),
                  "opcional": _strip_lt(l1[15:])},
        "notes": ["En la credencial del INE, el campo opcional suele traer el CIC y el identificador del ciudadano."]
        if l1[2:5] == "MEX" else None,
    })


MRZ_TD1 = IdDef(
    "MRZ_TD1", "INT", "persona", "documentado", True, ["credencial", "tarjeta de identidad", "ID card", "MRZ"],
    [(r"[AIC][A-Z<][A-Z<]{3}[A-Z0-9<]{25}\s*[0-9]{6}[0-9][MFX<][0-9]{6}[0-9][A-Z<]{3}[A-Z0-9<]{11}[0-9]\s*[A-Z<]{30}",
      False)],
    _mrz_td1_validate,
    normalize=lambda r: re.sub(r"\s", "", r.upper()),
    decode=_mrz_td1_decode,
)

ASIA_OCEANIA_GLOBAL: List[IdDef] = [
    CN_RIC, CN_USCC, IN_PAN, IN_GSTIN, IN_AADHAAR, JP_CN, KR_BRN, KR_RRN,
    AU_ABN, AU_ACN, AU_TFN, NZ_IRD, NZ_NZBN, LEI, MRZ_TD3, MRZ_TD1,
]
