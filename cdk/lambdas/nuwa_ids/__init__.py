"""nuwa-ids — reconocimiento de identificadores de personas y empresas por jurisdicción.

Port a Python de `lib/ids` del BFF (biblioteca nuwa-ids de Diego, dic 2026). Misma salida, con las
llaves en camelCase como en el BFF, para que ambos lados hablen el mismo JSON.

API principal:
  identify(valor, ...)                 ¿Qué identificador(es) puede ser este valor?
  find_identifiers(texto, ...)         Busca identificadores dentro de texto libre.
  validate_id(código, valor)           Valida un valor contra un identificador concreto.
  compare_with_subject(match, sujeto)  ¿Lo que codifica el ID es compatible con el sujeto investigado?
  catalog()                            Ficha legible de cada identificador y nombres de países.

El veredicto de compare_with_subject es contexto para el analista, no un descarte automático: el
riesgo sale del prompt o del árbol de reglas.
"""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from typing import Any, Dict, Iterable, List, Optional

from ._util import IdDef, date_to_string, default_normalize, strip_accents
from .defs_americas import AMERICAS, MX_STATES
from .defs_asia_global import ASIA_OCEANIA_GLOBAL
from .defs_europe import EUROPE
from .names_mx import clean_name, curp_keys, rfc_company_keys, rfc_person_keys, split_full_name, strip_legal_form

__all__ = [
    "DEFINITIONS", "get_definition", "identify", "find_identifiers", "validate_id", "compare_with_subject",
    "catalog", "split_full_name", "rfc_person_keys", "curp_keys", "rfc_company_keys", "strip_legal_form",
]

DEFINITIONS: List[IdDef] = [*AMERICAS, *EUROPE, *ASIA_OCEANIA_GLOBAL]
_BY_CODE: Dict[str, IdDef] = {d.code: d for d in DEFINITIONS}


def get_definition(code: str) -> Optional[IdDef]:
    return _BY_CODE.get(code)


def _selected(countries: Optional[Iterable[str]] = None, codes: Optional[Iterable[str]] = None,
              include_international: bool = True, entity: Optional[str] = None) -> List[IdDef]:
    countries = list(countries) if countries is not None else None
    codes = list(codes) if codes is not None else None
    out = []
    for d in DEFINITIONS:
        if codes is not None and d.code not in codes:
            continue
        if countries is not None and not (d.country in countries or (d.country == "INT" and include_international)):
            continue
        if entity and d.entity != "ambos" and d.entity != entity:
            continue
        out.append(d)
    return out


def _normalize(d: IdDef, raw: str) -> str:
    return (d.normalize or default_normalize)(raw)


def _build_match(d: IdDef, raw: str, normalized: str) -> Dict[str, Any]:
    validation = d.validate(normalized)
    decoded: Dict[str, Any] = {}
    if validation["ok"] and d.decode:
        try:
            decoded = d.decode(normalized)
        except Exception:  # noqa: BLE001 - igual que el BFF: un decode que falla no invalida
            decoded = {}
    return {
        "code": d.code, "country": d.country, "entity": decoded.get("entity") or d.entity, "raw": raw,
        "normalized": normalized, "formatted": d.format(normalized) if d.format else normalized,
        "validation": validation, "decoded": decoded, "confidence": "baja",
    }


def _base_confidence(d: IdDef, m: Dict[str, Any], keyword: bool, distinctive: bool) -> str:
    v = m["validation"]
    if v["checksumOk"] is True and d.checksum == "verificado" and (keyword or distinctive):
        return "alta"
    if v["checksumOk"] is True and (keyword or distinctive):
        return "alta" if keyword and distinctive else "media"
    if v["checksumOk"] is False:
        return "baja"  # verificador no estricto que no cuadra
    if d.checksum == "ninguno":
        return "alta" if keyword and distinctive else "media" if keyword or distinctive else "baja"
    return "media"


_RANK = {"alta": 0, "media": 1, "baja": 2}


@lru_cache(maxsize=None)
def _anchored(pattern: str) -> "re.Pattern[str]":
    return re.compile(r"(?:" + pattern + r")", re.IGNORECASE)


def identify(value: str, countries: Optional[Iterable[str]] = None, codes: Optional[Iterable[str]] = None,
             include_international: bool = True, entity: Optional[str] = None) -> List[Dict[str, Any]]:
    """Valida un valor suelto contra los identificadores seleccionados; de la lectura más confiable a la menos."""
    out = []
    for d in _selected(countries, codes, include_international, entity):
        m = _build_match(d, value, _normalize(d, value))
        if not m["validation"]["ok"]:
            continue
        # Para un valor suelto no hay contexto: el patrón «distintivo» (sin needs_context) sube la confianza.
        distinctive = any(not needs and _anchored(p).fullmatch(value.strip()) for p, needs in d.scan)
        m["confidence"] = _base_confidence(d, m, False, distinctive)
        out.append(m)
    return sorted(out, key=lambda x: _RANK[x["confidence"]])


def validate_id(code: str, value: str) -> Dict[str, Any]:
    d = _BY_CODE.get(code)
    if d is None:
        raise ValueError(f"Identificador desconocido: {code}")
    m = _build_match(d, value, _normalize(d, value))
    m["confidence"] = _base_confidence(d, m, True, True) if m["validation"]["ok"] else "baja"
    return m


def _fold(s: str) -> str:
    return strip_accents(s).upper().replace("Ñ", "N").replace(".", "")


@lru_cache(maxsize=None)
def _keyword_re(k: str) -> "re.Pattern[str]":
    return re.compile(r"(^|[^A-Z0-9])" + re.escape(_fold(k)) + r"([^A-Z0-9]|$)")


def _find_keyword(d: IdDef, text: str, start: int, end: int, window: int) -> Optional[str]:
    before = _fold(text[max(0, start - window):start])
    after = _fold(text[end:end + 20])
    for k in d.keywords:
        kr = _keyword_re(k)
        if kr.search(before) or kr.search(after):
            return k
    return None


@lru_cache(maxsize=None)
def _scan_re(pattern: str) -> "re.Pattern[str]":
    # Equivale a (?<![\p{L}\p{N}])…(?![\p{L}\p{N}]) del BFF: [^\W_] son letras y números Unicode.
    return re.compile(r"(?<![^\W_])(?:" + pattern + r")(?![^\W_])", re.IGNORECASE)


def find_identifiers(text: str, countries: Optional[Iterable[str]] = None, codes: Optional[Iterable[str]] = None,
                     include_international: bool = True, entity: Optional[str] = None,
                     context_window: int = 40, include_weak: bool = False) -> List[Dict[str, Any]]:
    """Busca identificadores en texto libre: una coincidencia por tramo, con las demás lecturas en `alternatives`.

    `start`/`end` cuentan caracteres (en el BFF cuentan unidades UTF-16; solo difieren con emojis y similares).
    """
    found: List[Dict[str, Any]] = []
    for d in _selected(countries, codes, include_international, entity):
        for p, needs in d.scan:
            for mm in _scan_re(p).finditer(text):
                raw = mm.group(0)
                start, end = mm.start(), mm.end()
                m = _build_match(d, raw, _normalize(d, raw))
                if not m["validation"]["ok"]:
                    continue
                kw = _find_keyword(d, text, start, end, context_window)
                if needs and not kw and not include_weak:
                    continue
                m["start"], m["end"] = start, end
                if kw is not None:
                    m["keyword"] = kw
                m["confidence"] = _base_confidence(d, m, kw is not None, not needs)
                found.append(m)
    # Agrupa por tramo: si varias lecturas se solapan, gana la de mayor confianza (y con palabra clave).
    found.sort(key=lambda x: (_RANK[x["confidence"]], 0 if x.get("keyword") else 1, -(x["end"] - x["start"])))
    kept: List[Dict[str, Any]] = []
    for m in found:
        overlap = next((k for k in kept if m["start"] < k["end"] and k["start"] < m["end"]), None)
        if overlap is not None:
            if overlap["code"] != m["code"]:
                alts = overlap.setdefault("alternatives", [])
                if m["code"] not in alts:
                    alts.append(m["code"])
            continue
        kept.append(m)
    return sorted(kept, key=lambda x: x["start"])


# ───────────────────────── Comparación contra el sujeto ─────────────────────────

def _parse_iso(s: Optional[str]):
    if not s:
        return None
    m = re.fullmatch(r"([0-9]{4})-([0-9]{2})-([0-9]{2})", s)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def _check(campo: str, esperado: Any, encontrado: Any, resultado: str, determinante: bool,
           nota: Optional[str] = None) -> Dict[str, Any]:
    c = {"campo": campo, "esperado": esperado, "encontrado": encontrado, "resultado": resultado,
         "determinante": determinante}
    if nota is not None:
        c["nota"] = nota
    return {k: v for k, v in c.items() if v is not None}


def _compare_date(decoded: Dict[str, Any], subject: Dict[str, Any], checks: List[Dict[str, Any]]) -> None:
    d = decoded.get("date")
    if not d:
        return
    founding = d.get("kind") == "constitucion"
    fn, fc = subject.get("fechaNacimiento"), subject.get("fechaConstitucion")
    s = _parse_iso(fc if founding else fn) or _parse_iso(fn if fn is not None else fc)
    if not s:
        return
    sy, sm, sd = s
    campo = "fecha de constitución" if founding else "fecha de nacimiento"
    if d.get("centuryCertain") and d.get("year"):
        year_ok = d["year"] == sy
    else:
        year_ok = d.get("yy") == sy % 100 or d.get("year") == sy
    month_ok = d.get("month") is None or d.get("month") == sm
    day_ok = d.get("day") is None or d.get("day") == sd
    ok = year_ok and month_ok and day_ok
    if not d.get("centuryCertain"):
        nota = "El ID solo trae el año en dos dígitos; se compara sin siglo."
    elif d.get("day") is None:
        nota = "El ID solo trae año y mes."
    else:
        nota = None
    checks.append(_check(campo, f"{sy}-{str(sm).zfill(2)}-{str(sd).zfill(2)}", date_to_string(d),
                         "coincide" if ok else "no_coincide", True, nota))


def _name_parts_from_subject(subject: Dict[str, Any]) -> List[Dict[str, Any]]:
    if subject.get("apellidoPaterno") and subject.get("nombres"):
        return [{"nombres": subject["nombres"], "paterno": subject["apellidoPaterno"],
                 "materno": subject.get("apellidoMaterno"), "orden": "campos separados"}]
    return split_full_name(subject["nombre"]) if subject.get("nombre") else []


def _uniq(items: Iterable[str]) -> List[str]:
    out: List[str] = []
    for x in items:
        if x not in out:
            out.append(x)
    return out


def _compare_mx_name_key(code: str, n: str, subject: Dict[str, Any], checks: List[Dict[str, Any]]) -> None:
    if code == "MX_RFC_PM":
        if not subject.get("nombre"):
            return
        keys = rfc_company_keys(subject["nombre"])
        found = n[:3]
        hit = found in keys
        checks.append(_check(
            "clave de la razón social (RFC)", found if hit else " o ".join(keys), found,
            "coincide" if hit else "dudoso", False,
            None if hit else "El SAT aplica excepciones (siglas, números, nombres en otro idioma); "
                             "una diferencia no descarta por sí sola."))
        return
    parts = _name_parts_from_subject(subject)
    if not parts:
        return
    found = n[:4]
    if code == "MX_RFC_PF":
        keys = _uniq(k for p in parts for k in rfc_person_keys(p))
        hit = found in keys
        checks.append(_check(
            "clave del nombre (RFC)", found if hit else " o ".join(keys), found, "coincide" if hit else "dudoso", False,
            None if hit else "Puede deberse a un apellido compuesto, un segundo nombre o un nombre registrado distinto."))
    elif code == "MX_CURP":
        ks = [k for p in parts for k in curp_keys(p)]
        keys = _uniq(k["key"] for k in ks)
        cons = _uniq(k["consonants"] for k in ks)
        key_ok = found in keys
        cons_ok = n[13:16] in cons
        both = key_ok and cons_ok
        esperado = f"{found} / consonantes {n[13:16]}" if both else \
            f"{' o '.join(keys)} / consonantes {' o '.join(cons)}"
        checks.append(_check(
            "clave del nombre (CURP)", esperado, f"{found} / consonantes {n[13:16]}",
            "coincide" if both else "dudoso" if key_ok or cons_ok else "no_coincide", False,
            None if both else "Nombre y CURP no cuadran del todo; confirma el nombre registrado antes de descartar."))


def _embedded_checks(decoded: Dict[str, Any], subject: Dict[str, Any], checks: List[Dict[str, Any]]) -> None:
    ids = subject.get("ids") or {}
    for e in decoded.get("embedded") or []:
        known = ids.get(e["code"])
        if not known:
            continue
        d = _BY_CODE.get(e["code"])

        def norm(v: str, d: Optional[IdDef] = d) -> str:
            return re.sub(r"^0+", "", ((d.normalize if d else None) or default_normalize)(v))

        ok = norm(known) == norm(e["value"])
        checks.append(_check(f"{e['code']} contenido", known, e["value"], "coincide" if ok else "no_coincide", True))


def compare_with_subject(match: Dict[str, Any], subject: Dict[str, Any]) -> Dict[str, Any]:
    """Compara lo que codifica un identificador contra los datos conocidos del sujeto.

    `match` es un resultado de validate_id/identify/find_identifiers o un dict {"code", "value"}.
    `subject` usa las llaves del BFF: tipo, nombre, nombres, apellidoPaterno, apellidoMaterno,
    fechaNacimiento, fechaConstitucion (AAAA-MM-DD), sexo, entidadNacimiento, ids.
    """
    m = match if "validation" in match else validate_id(match["code"], match["value"])
    checks: List[Dict[str, Any]] = []
    if not m["validation"]["ok"]:
        return {"veredicto": "sin_datos", "checks": checks,
                "resumen": f"El valor no es un {m['code']} válido: {' '.join(m['validation']['errors'])}"}
    d = m["decoded"]
    tipo = subject.get("tipo")
    ent = d.get("entity")
    if tipo and ent and ent != "ambos" and ent != tipo:
        checks.append(_check("tipo de titular", tipo, ent, "no_coincide", True))
    elif tipo and ent and ent != "ambos":
        checks.append(_check("tipo de titular", tipo, ent, "coincide", False))
    _compare_date(d, subject, checks)
    sexo = subject.get("sexo")
    if sexo and d.get("sex") and d["sex"] != "X":
        checks.append(_check("sexo", sexo, d["sex"], "coincide" if d["sex"] == sexo else "no_coincide", True))
    ent_nac = subject.get("entidadNacimiento")
    if m["code"] == "MX_CURP" and ent_nac:
        if len(ent_nac) == 2:
            want = ent_nac.upper()
        else:
            want = next((k for k, v in MX_STATES.items() if clean_name(v) == clean_name(ent_nac)), None)
        if want:
            got = m["normalized"][11:13]
            checks.append(_check("entidad de nacimiento", f"{want} ({MX_STATES.get(want) or '¿?'})",
                                 f"{got} ({d.get('place')})", "coincide" if want == got else "no_coincide", True))
    if m["code"] in ("MX_RFC_PF", "MX_RFC_PM", "MX_CURP"):
        _compare_mx_name_key(m["code"], m["normalized"], subject, checks)
    if m["code"] == "IN_PAN" and ent == "persona":
        surname = subject.get("apellidoPaterno")
        if surname is None and subject.get("nombre"):
            toks = subject["nombre"].strip().split()
            surname = toks[-1] if toks else None
        if surname:
            initial = clean_name(surname)[:1] or None
            got = m["normalized"][4]
            checks.append(_check("inicial del apellido (PAN)", initial, got,
                                 "coincide" if initial == got else "dudoso", False))
    if m["code"] in ("MRZ_TD3", "MRZ_TD1") and subject.get("nombre") and d.get("extra"):
        ex = d["extra"]
        mrz_tokens = set(clean_name(f"{ex.get('apellidos')} {ex.get('nombres')}").replace("Ñ", "N").split(" "))
        subj_tokens = [t for t in clean_name(subject["nombre"]).replace("Ñ", "N").split(" ") if len(t) > 2]
        hits = sum(1 for t in subj_tokens if t in mrz_tokens)
        res = "coincide" if hits >= min(2, len(subj_tokens)) else "dudoso" if hits else "no_coincide"
        checks.append(_check("nombre (MRZ)", subject["nombre"], f"{ex.get('nombres')} {ex.get('apellidos')}", res, False))
    _embedded_checks(d, subject, checks)

    hard_miss = [c for c in checks if c["determinante"] and c["resultado"] == "no_coincide"]
    hard_hit = [c for c in checks if c["determinante"] and c["resultado"] == "coincide"]
    soft_hit = [c for c in checks if not c["determinante"] and c["resultado"] == "coincide"]
    soft_miss = [c for c in checks if not c["determinante"] and c["resultado"] != "coincide"]
    if hard_miss:
        veredicto = "descartado"
        resumen = "No corresponde al sujeto: " + "; ".join(
            f"{c['campo']} ({c.get('encontrado')} frente a {c.get('esperado')})" for c in hard_miss) + "."
    elif hard_hit:
        veredicto = "consistente"
        revisar = f"; revisar {', '.join(c['campo'] for c in soft_miss)}" if soft_miss else ""
        resumen = f"Compatible con el sujeto: coincide {', '.join(c['campo'] for c in hard_hit)}{revisar}."
    elif soft_hit and not soft_miss:
        veredicto = "indicio"
        resumen = f"Solo coincide {', '.join(c['campo'] for c in soft_hit)}: es un indicio, no confirma identidad."
    elif soft_miss:
        veredicto = "dudoso"
        resumen = f"Hay diferencias no determinantes ({', '.join(c['campo'] for c in soft_miss)}) y ningún dato que confirme."
    else:
        veredicto = "sin_datos"
        resumen = "El identificador no trae datos comparables con lo que se sabe del sujeto."
    return {"veredicto": veredicto, "checks": checks, "resumen": resumen}


# ───────────────────────── Catálogo ─────────────────────────

@lru_cache(maxsize=1)
def catalog() -> Dict[str, Any]:
    """Ficha de cada identificador (`identificadores`) y nombres de países (`paises`), de catalogo.json."""
    with open(os.path.join(os.path.dirname(__file__), "catalogo.json"), encoding="utf-8") as f:
        return json.load(f)
