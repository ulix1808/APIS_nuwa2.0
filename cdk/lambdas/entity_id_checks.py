"""Avisos de identificadores al crear o editar una entidad (nuwa-ids de Diego, paso 5B).

Solo avisa: nunca rechaza ni cambia lo que se guarda (sin reglas duras, Ulises 29 nov). El cruce con listas usa el
`type` genérico de cada «Otro identificador»; si trae `code` del catálogo, el tipo sale de su campo `tipoLista`.
"""

from __future__ import annotations

from typing import Any, Optional

import nuwa_ids

# Tipos genéricos de «Otro identificador». ssn y uscc son tipos que OFAC ya usa (watchlist_ofac._ID_TYPES).
OTHER_ID_TYPES = ("cedula", "passport", "national_id", "tax_id", "ssn", "uscc", "other")

# México tiene sus campos (RFC, CURP) y la MRZ ocupa varias líneas: no van en «Otro identificador».
_EXCLUDED_PREFIXES = ("MX_", "MRZ_")


def _catalog_by_code() -> dict[str, dict[str, Any]]:
    return {e["code"]: e for e in nuwa_ids.catalog()["identificadores"]}


def other_id_code(code: Any) -> Optional[str]:
    """Código del catálogo aceptado en «Otro identificador», o None."""
    c = str(code or "").strip().upper()
    if not c or c.startswith(_EXCLUDED_PREFIXES) or nuwa_ids.get_definition(c) is None:
        return None
    return c


def list_type_for_code(code: str) -> str:
    """Tipo genérico con el que el cruce de listas compara este identificador."""
    t = (_catalog_by_code().get(code) or {}).get("tipoLista") or "other"
    return t if t in OTHER_ID_TYPES else "other"


def _id_name(code: str) -> str:
    e = _catalog_by_code().get(code) or {}
    country = nuwa_ids.catalog()["paises"].get(nuwa_ids.get_definition(code).country, "")
    name = e.get("nombre") or code
    return f"{name} ({country})" if country and country != "Internacional" else name


def _warning(field: str, code: str, value: str, message: str) -> dict[str, str]:
    return {"field": field, "code": code, "value": value, "message": message}


def _validation_message(v: dict[str, Any]) -> str:
    return " ".join((v.get("errors") or []) + (v.get("warnings") or []))


def _check_mx(field: str, value: str, party_type: str, name: str) -> list[dict[str, str]]:
    person = party_type != "organization"
    out: list[dict[str, str]] = []
    if field == "curp":
        if not person:
            out.append(_warning("curp", "MX_CURP", value, "Una empresa no tiene CURP: revisa si es la de un socio o representante."))
            return out
        code = "MX_CURP"
    else:
        code = "MX_RFC_PF" if person else "MX_RFC_PM"
        other = "MX_RFC_PM" if person else "MX_RFC_PF"
        if not nuwa_ids.validate_id(code, value)["validation"]["ok"] and nuwa_ids.validate_id(other, value)["validation"]["ok"]:
            msg = ("Este RFC es de persona moral (12 caracteres) y la entidad es persona física." if person
                   else "Este RFC es de persona física (13 caracteres) y la entidad es una empresa.")
            out.append(_warning("rfc", other, value, msg))
            return out
    m = nuwa_ids.validate_id(code, value)
    v = m["validation"]
    label = "CURP" if field == "curp" else "RFC"
    if not v["ok"] or v.get("warnings"):
        out.append(_warning(field, code, value, f"{label}: {_validation_message(v)}"))
    if not v["ok"] or not name:
        return out
    cmp = nuwa_ids.compare_with_subject(m, {"nombre": name, "tipo": "persona" if person else "empresa"})
    for c in cmp["checks"]:
        if c["resultado"] in ("dudoso", "no_coincide") and c["campo"].startswith("clave "):
            out.append(_warning(field, code, value,
                                f"{label}: las letras iniciales no corresponden al nombre de la entidad "
                                f"(se esperaba {c['esperado']}). Revisa la captura; no descarta la identidad."))
    return out


def identifier_warnings(fields: dict[str, Any]) -> list[dict[str, str]]:
    """Avisos para los campos ya resueltos de una entidad (rfc, curp, other_ids, party_type, name)."""
    out: list[dict[str, str]] = []
    party_type = fields.get("party_type") or "individual"
    name = fields.get("name") or ""
    for field in ("rfc", "curp"):
        value = fields.get(field)
        if value:
            try:
                out.extend(_check_mx(field, str(value), party_type, name))
            except Exception:  # noqa: BLE001 - un aviso nunca debe impedir guardar
                pass
    for item in fields.get("other_ids") or []:
        code = item.get("code")
        if not code:
            continue
        try:
            m = nuwa_ids.validate_id(code, item["value"])
        except Exception:  # noqa: BLE001
            continue
        v = m["validation"]
        if not v["ok"] or v.get("warnings"):
            out.append(_warning("otherIds", code, item["value"], f"{_id_name(code)}: {_validation_message(v)}"))
        holder = (m.get("decoded") or {}).get("entity")
        if holder and holder != "ambos" and v["ok"]:
            person = party_type != "organization"
            if (holder == "empresa") == person:
                kind = "de empresa" if holder == "empresa" else "de persona"
                out.append(_warning("otherIds", code, item["value"],
                                    f"{_id_name(code)}: es un identificador {kind} y la entidad es "
                                    f"{'persona física' if person else 'una empresa'}."))
    return out
