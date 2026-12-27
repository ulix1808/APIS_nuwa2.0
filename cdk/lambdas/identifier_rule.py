"""RFC y CURP del sujeto contra el que trae una fuente (Ulises, 21 dic 2026).

Port de lib/subject-identifier-check.ts del BFF (misma regla, mismos textos): solo se descarta si la fuente trae
OTRO RFC o CURP completo y válido. Ningún otro dato (fecha, sexo, estado) descarta por sí solo.

- "same"   → mismo RFC o CURP: identidad confirmada.
- "other"  → otro RFC o CURP: descartada.
- "review" → no alcanza para descartar: solo cambia la homoclave, RFC contra CURP que no cuadran, o un
             identificador cuyo dígito verificador no corresponde (posible error de captura).
- "none"   → no hay con qué comparar (falta, incompleto, genérico, otro tipo de documento).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

import nuwa_ids

GENERIC_RFC = {"XAXX010101000", "XEXX010101000"}
_CODE = {"rfc_pf": "MX_RFC_PF", "rfc_pm": "MX_RFC_PM", "curp": "MX_CURP"}
_RFC_PF = re.compile(r"^[A-Z&Ñ]{4}\d{6}[A-Z0-9]{3}$")
_RFC_PM = re.compile(r"^[A-Z&Ñ]{3}\d{6}[A-Z0-9]{3}$")
_CURP = re.compile(r"^[A-Z]{4}\d{6}[HM][A-Z]{5}[A-Z0-9]{2}$")


@dataclass(frozen=True)
class IdCheck:
    outcome: str  # same | other | review | none
    kind: Optional[str] = None  # rfc | curp (tipo del identificador de la fuente)
    reason: Optional[str] = None  # equal | different | homoclave | rfc_vs_curp | check_digit


@dataclass(frozen=True)
class _Parsed:
    type: str
    kind: str
    value: str
    check_digit_ok: bool


def normalize_identifier(raw: str) -> str:
    """Igual que normalizeIdentifier del BFF: quita espacios, guiones, guion bajo y puntos; mayúsculas."""
    return re.sub(r"[\s\-_.]", "", raw or "").upper()


def classify(raw: str) -> tuple[str, str]:
    """(tipo, normalizado) como classifyIdentifier del BFF, solo para RFC y CURP."""
    n = normalize_identifier(raw)
    if len(n) == 18 and _CURP.match(n):
        return "curp", n
    if len(n) == 13 and _RFC_PF.match(n):
        return "rfc_pf", n
    if len(n) == 12 and _RFC_PM.match(n):
        return "rfc_pm", n
    return "unknown", n


def _parse(raw: Optional[str]) -> Optional[_Parsed]:
    t, value = classify(str(raw or ""))
    if t not in _CODE or value in GENERIC_RFC:
        return None
    v = nuwa_ids.validate_id(_CODE[t], value)["validation"]
    # En la CURP el dígito verificador invalida; si es el único error se trata como posible captura mala.
    only_check_digit = t == "curp" and v["checksumOk"] is False and len(v["errors"]) == 1
    if not v["ok"] and not only_check_digit:
        return None
    return _Parsed(t, "curp" if t == "curp" else "rfc", value, v["checksumOk"] is not False)


def compare_subject_identifier(subject_id: Optional[str], source_id: Optional[str]) -> IdCheck:
    subject, source = _parse(subject_id), _parse(source_id)
    if not subject or not source:
        return IdCheck("none")
    kind = source.kind
    if subject.value == source.value:
        return IdCheck("same", kind, "equal")
    if subject.kind != source.kind:
        # Comparten letras del nombre y fecha (10 caracteres). Si cuadran no prueban identidad; si no, alerta.
        fits = "rfc_pm" not in (subject.type, source.type) and subject.value[:10] == source.value[:10]
        return IdCheck("none") if fits else IdCheck("review", kind, "rfc_vs_curp")
    tail = 2 if kind == "curp" else 3
    if subject.value[:-tail] == source.value[:-tail]:
        return IdCheck("review", kind, "homoclave")
    if not subject.check_digit_ok or not source.check_digit_ok:
        return IdCheck("review", kind, "check_digit")
    return IdCheck("other", kind, "different")


def subject_identifier_note(check: IdCheck, language: str = "es") -> str:
    """Texto para el cliente; vacío cuando no hay nada que decir."""
    ident = "CURP" if check.kind == "curp" else "RFC"
    curp = check.kind == "curp"
    en = language == "en"
    if check.reason == "equal":
        return (f"The source gives the same {ident} as the subject." if en
                else f"La fuente trae {'la misma CURP' if curp else 'el mismo RFC'} del sujeto.")
    if check.reason == "different":
        return (f"Another {ident}: the source gives a {ident} different from the subject's. It is another person or company."
                if en else
                f"{'Otra CURP' if curp else 'Otro RFC'}: la fuente trae {'una CURP distinta a la' if curp else 'un RFC distinto al'}"
                f" del sujeto. Es otra persona o empresa.")
    if check.reason == "homoclave":
        return (f"To review: the {ident} matches except for its last characters. It may be a typing error or another person "
                f"or company with the same key and date." if en else
                f"Por revisar: {'la CURP' if curp else 'el RFC'} coincide salvo los últimos caracteres. Puede ser un error de "
                f"captura u otra persona o empresa con la misma clave y fecha.")
    if check.reason == "rfc_vs_curp":
        return ("To review: the subject and the source have different ID types (RFC and CURP), and their name key or date "
                "do not match." if en else
                "Por revisar: el sujeto y la fuente tienen identificadores de distinto tipo (RFC y CURP), y la clave del "
                "nombre o la fecha no coinciden.")
    if check.reason == "check_digit":
        return (f"To review: the {ident} is different, but the check digit of one of them is wrong. It may be a typing error."
                if en else
                f"Por revisar: {'la CURP es distinta' if curp else 'el RFC es distinto'}, pero el dígito verificador de uno "
                f"de los dos no corresponde. Puede ser un error de captura.")
    return ""


_SEX = {"M": "hombre", "F": "mujer"}


def decoded_summary(raw: str) -> str:
    """«CURP GARD850101HDFRRN04: nacimiento 1985-01-01, hombre, Ciudad de México»; vacío si no es RFC/CURP válido."""
    t, value = classify(raw)
    if t not in _CODE or value in GENERIC_RFC:
        return ""
    m = nuwa_ids.validate_id(_CODE[t], value)
    if not m["validation"]["ok"]:
        return ""
    d = m.get("decoded") or {}
    date = d.get("date") or {}
    bits = []
    if date.get("year") and date.get("month") and date.get("day"):
        what = "constitución" if t == "rfc_pm" else "nacimiento"
        bits.append(f"{what} {date['year']}-{date['month']:02d}-{date['day']:02d}")
    if d.get("sex") in _SEX:
        bits.append(_SEX[d["sex"]])
    if t == "curp" and d.get("place"):
        bits.append(d["place"])
    label = "CURP" if t == "curp" else "RFC"
    return f"{label} {value}: {', '.join(bits)}" if bits else ""


def birth_date(raw: Optional[str]) -> Optional[str]:
    """Fecha (AAAA-MM-DD) que indica un RFC de persona o una CURP válidos; None si no hay."""
    t, value = classify(str(raw or ""))
    if t not in ("rfc_pf", "curp") or value in GENERIC_RFC:
        return None
    m = nuwa_ids.validate_id(_CODE[t], value)
    date = (m.get("decoded") or {}).get("date") or {}
    if not m["validation"]["ok"] or not (date.get("year") and date.get("month") and date.get("day")):
        return None
    return f"{date['year']}-{date['month']:02d}-{date['day']:02d}"
