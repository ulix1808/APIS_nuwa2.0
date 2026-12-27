"""Utilidades comunes (port de lib/ids/util.ts y checksums.ts del BFF)."""

from __future__ import annotations

import datetime as _dt
import re
import unicodedata
from typing import Any, Callable, Dict, List, Optional, Sequence

# ───────────────────────── resultados y fechas ─────────────────────────

_DEFAULT_SEP = re.compile(r"[\s.\-/,_]")


def default_normalize(raw: str) -> str:
    """Mayúsculas, sin espacios, puntos, guiones, diagonales ni comas."""
    return _DEFAULT_SEP.sub("", raw.upper())


def result(errors: Optional[List[str]] = None, checksum_ok: Optional[bool] = None,
           warnings: Optional[List[str]] = None) -> Dict[str, Any]:
    errors = list(errors or [])
    return {"ok": not errors, "checksumOk": checksum_ok, "errors": errors, "warnings": list(warnings or [])}


def with_checksum(errors: List[str], ok: bool, strict: bool, warnings: Optional[List[str]] = None,
                  label: str = "dígito verificador") -> Dict[str, Any]:
    """Si el verificador es estricto y falla, es error; si no es estricto, es aviso."""
    warnings = list(warnings or [])
    errors = list(errors)
    if not ok:
        if strict:
            errors.append(f"El {label} no corresponde.")
        else:
            warnings.append(f"El {label} no corresponde (no invalida: hay números reales que no lo cumplen).")
    return result(errors, ok, warnings)


def is_valid_date(y: int, m: int, d: int) -> bool:
    if m < 1 or m > 12 or d < 1:
        return False
    try:
        _dt.date(y, m, d)
        return True
    except ValueError:
        return False


# Las pruebas fijan el año para que los casos con año en dos dígitos no cambien al pasar el año nuevo.
_FIXED_YEAR: Optional[int] = None


def _now_year() -> int:
    return _FIXED_YEAR if _FIXED_YEAR is not None else _dt.datetime.now(_dt.timezone.utc).year


def date_from_yy(yy: int, m: int, d: int, kind: str, now_year: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """Fecha con año de dos dígitos. Elige el siglo más reciente que no quede en el futuro."""
    ny = now_year if now_year is not None else _now_year()
    year = 2000 + yy
    if year > ny:
        year -= 100
    # 29 de febrero: puede valer en un siglo y no en otro.
    if not is_valid_date(year, m, d) and not is_valid_date(year - 100, m, d) and not is_valid_date(2000, m, d):
        return None
    return {"yy": yy, "year": year, "month": m, "day": d, "kind": kind, "centuryCertain": False}


def full_date(year: int, m: int, d: int, kind: str) -> Optional[Dict[str, Any]]:
    if not is_valid_date(year, m, d):
        return None
    return {"year": year, "yy": year % 100, "month": m, "day": d, "kind": kind, "centuryCertain": True}


def pad2(n: int) -> str:
    return str(n).zfill(2)


def date_to_string(d: Dict[str, Any]) -> str:
    md = f"{pad2(d['month']) if d.get('month') else '??'}-{pad2(d['day']) if d.get('day') else '??'}"
    if d.get("year") and d.get("centuryCertain"):
        return f"{d['year']}-{md}"
    if d.get("yy") is not None:
        return f"(19|20){pad2(d['yy'])}-{md}"
    return f"????-{md}"


def strip_accents(s: str) -> str:
    """Quita acentos y diéresis, pero conserva la Ñ."""
    s = s.replace("ñ", "\u0001").replace("Ñ", "\u0002")
    s = unicodedata.normalize("NFD", s)
    s = re.sub("[\u0300-\u036f]", "", s)
    return s.replace("\u0001", "ñ").replace("\u0002", "Ñ")


def at(seq: Sequence[Any], i: int) -> Any:
    """Índice seguro como en JavaScript: fuera de rango (o negativo) devuelve None."""
    return seq[i] if 0 <= i < len(seq) else None


def js_char(s: str, i: int) -> str:
    """Carácter como en JavaScript: fuera de rango da «undefined» (así formatea el BFF un valor incompleto)."""
    if i < 0:
        i += len(s)
    return s[i] if 0 <= i < len(s) else "undefined"


def clean(d: Dict[str, Any]) -> Dict[str, Any]:
    """Quita las llaves con None (equivale a las propiedades `undefined` del BFF)."""
    return {k: v for k, v in d.items() if v is not None}


# ───────────────────────── dígitos verificadores ─────────────────────────

DIGITS = "0123456789"


def luhn_checksum(value: str, alphabet: str = DIGITS) -> int:
    """Luhn (ISO/IEC 7812), con alfabeto opcional para la variante mod N."""
    n = len(alphabet)
    total = 0
    for i, ch in enumerate(reversed(value)):
        v = alphabet.find(ch)
        if v < 0:
            return -1
        if i % 2 == 1:
            d = v * 2
            total += d // n + d % n
        else:
            total += v
    return total % n


def luhn_valid(value: str, alphabet: str = DIGITS) -> bool:
    return luhn_checksum(value, alphabet) == 0


def mod97(value: str) -> int:
    """ISO 7064 MOD 97-10 (LEI, IBAN). Letras A=10 … Z=35. Válido si el resultado es 1."""
    rem = 0
    for c in value:
        v = c if c in DIGITS else str(ord(c) - 55)
        for d in v:
            rem = (rem * 10 + int(d)) % 97
    return rem


def mod11_10(value: str) -> int:
    """ISO 7064 MOD 11,10 (Steuer-ID y USt-IdNr de Alemania). Válido si el resultado es 1."""
    check = 5
    for c in value:
        check = ((((check or 10) * 2) % 11) + int(c)) % 10
    return check


_VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def verhoeff(value: str) -> int:
    """Verhoeff (Aadhaar de India). Válido si el resultado es 0."""
    c = 0
    for i, ch in enumerate(reversed(value)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(ch)]]
    return c


def gs1_check_digit(body: str) -> str:
    """GS1 mod 10 (GTIN/GLN; NZBN). Devuelve el dígito verificador esperado."""
    total = 0
    for i, ch in enumerate(reversed(body)):
        total += int(ch) * (3 if i % 2 == 0 else 1)
    return str((10 - total % 10) % 10)


def icao_check_digit(field: str) -> str:
    """ICAO 9303 (zona MRZ): pesos 7-3-1, '<' = 0, letras A=10 … Z=35."""
    w = (7, 3, 1)
    total = 0
    for i, c in enumerate(field):
        v = 0 if c == "<" else int(c) if c in DIGITS else ord(c) - 55
        total += v * w[i % 3]
    return str(total % 10)


def weighted_sum(digits: str, weights: Sequence[int]) -> int:
    total = 0
    for i in range(min(len(weights), len(digits))):
        total += int(digits[i]) * weights[i]
    return total


class IdDef:
    """Definición de un identificador (equivale a IdDefinition del BFF)."""

    __slots__ = ("code", "country", "entity", "checksum", "checksum_strict", "keywords", "scan",
                 "normalize", "validate", "decode", "format")

    def __init__(self, code: str, country: str, entity: str, checksum: str, checksum_strict: bool,
                 keywords: List[str], scan: List[tuple], validate: Callable[[str], Dict[str, Any]],
                 decode: Optional[Callable[[str], Dict[str, Any]]] = None,
                 normalize: Optional[Callable[[str], str]] = None,
                 format: Optional[Callable[[str], str]] = None) -> None:  # noqa: A002 - mismo nombre que el BFF
        self.code = code
        self.country = country
        self.entity = entity
        self.checksum = checksum
        self.checksum_strict = checksum_strict
        self.keywords = keywords
        # Cada patrón: (expresión sin anclas, needs_context)
        self.scan = scan
        self.normalize = normalize
        self.validate = validate
        self.decode = decode
        self.format = format
