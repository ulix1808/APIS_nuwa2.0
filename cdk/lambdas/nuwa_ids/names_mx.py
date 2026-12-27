"""Claves derivadas del nombre para RFC y CURP (México). Port de lib/ids/names-mx.ts.

Reglas generales del SAT (RFC) y RENAPO (CURP). Hay excepciones que el SAT resuelve caso por
caso, así que la clave se usa como indicio, nunca como dato determinante.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from ._util import strip_accents

PARTICLES = {"DA", "DAS", "DE", "DEL", "DER", "DI", "DIE", "DD", "EL", "LA", "LOS", "LAS", "LE", "LES", "MAC", "MC",
             "VAN", "VON", "Y"}
SKIP_GIVEN = {"JOSE", "J", "MARIA", "MA", "M"}

RFC_BLACKLIST = set((
    "BUEI BUEY CACA CACO CAGA CAGO CAKA CAKO COGE COJA COJE COJI COJO CULO FETO GUEY JOTO KACA "
    "KACO KAGA KAGO KAKA KOGE KOJO KULO MAME MAMO MEAR MEAS MEON MION MOCO MULA PEDA PEDO PENE PUTA PUTO QULO RATA RUIN"
).split(" "))

CURP_BLACKLIST = set((
    "BACA BAKA BUEI BUEY CACA CACO CAGA CAGO CAKA CAKO COGE COGI COJA COJE COJI COJO COLA CULO "
    "FALO FETO GETA GUEI GUEY JETA JOTO KACA KACO KAGA KAGO KAKA KAKO KOGE KOGI KOJA KOJE KOJI KOJO KOLA KULO LILO LOCA "
    "LOCO LOKA LOKO MAME MAMO MEAR MEAS MEON MIAR MION MOCO MOKO MULA MULO NACA NACO PEDA PEDO PENE PIPI PITO POPO PUTA "
    "PUTO QULO RATA ROBA ROBE ROBO RUIN SENO TETA VACA VAGA VAGO VAKA VUEI VUEY WUEI WUEY"
).split(" "))

VOWELS = "AEIOU"

_NOT_NAME = re.compile(r"[^A-ZÑ&\s]")
_SPACES = re.compile(r"\s+")


def _uniq(items) -> List[str]:
    out: List[str] = []
    for x in items:
        if x not in out:
            out.append(x)
    return out


def clean_name(s: str) -> str:
    """Mayúsculas, sin acentos (conserva Ñ), solo letras y espacios."""
    return _SPACES.sub(" ", _NOT_NAME.sub(" ", strip_accents(s).upper())).strip()


def _words(s: str) -> List[str]:
    return [w for w in clean_name(s).split(" ") if w]


def _significant(s: str) -> List[str]:
    """Palabras significativas (sin partículas). Si todo es partícula, devuelve las originales."""
    w = _words(s)
    sig = [x for x in w if x not in PARTICLES]
    return sig if sig else w


def _first_internal_vowel(w: str) -> str:
    for ch in w[1:]:
        if ch in VOWELS:
            return ch
    return "X"


def _first_internal_consonant(w: str) -> str:
    for ch in w[1:]:
        if ch not in VOWELS and re.match(r"[A-ZÑ]", ch):
            return ch
    return "X"


def split_full_name(full: str) -> List[Dict[str, str]]:
    """Posibles maneras de partir un nombre completo en nombre(s) y apellidos.

    Agrupa partículas con la palabra siguiente («DE LA CRUZ» es un solo apellido).
    """
    units: List[str] = []
    buf: List[str] = []
    for x in _words(full):
        buf.append(x)
        if x not in PARTICLES:
            units.append(" ".join(buf))
            buf = []
    if buf:
        units.append(" ".join(buf))
    out: List[Dict[str, str]] = []
    if len(units) >= 3:
        out.append({"nombres": " ".join(units[:-2]), "paterno": units[-2], "materno": units[-1],
                    "orden": "nombre(s) paterno materno"})
        out.append({"nombres": " ".join(units[2:]), "paterno": units[0], "materno": units[1],
                    "orden": "paterno materno nombre(s)"})
    if len(units) >= 2:
        out.append({"nombres": " ".join(units[:-1]), "paterno": units[-1], "orden": "nombre(s) apellido (sin materno)"})
    return out


def _given_options(nombres: str) -> List[str]:
    g = _significant(nombres)
    if not g:
        return []
    opts: List[str] = []
    if len(g) > 1 and g[0] in SKIP_GIVEN:
        opts.append(g[1])
    if g[0] not in opts:
        opts.append(g[0])
    return opts


def _enie_variants(k: str) -> List[str]:
    """Variantes con Ñ y con X (el SAT y RENAPO no siempre tratan igual la Ñ)."""
    return [k, k.replace("Ñ", "X")] if "Ñ" in k else [k]


def _first(lst: List[str]) -> str:
    return lst[0] if lst else ""


def rfc_person_keys(parts: Dict[str, Optional[str]]) -> List[str]:
    """Clave de 4 letras del RFC de persona física."""
    p = _first(_significant(parts.get("paterno") or ""))
    materno = parts.get("materno")
    m = _first(_significant(materno)) if materno else ""
    out: List[str] = []
    for n in _given_options(parts.get("nombres") or ""):
        if not p:
            continue
        if not m:
            k = p[:2] + n[:2]
        elif len(p) <= 2:
            k = p[0] + m[0] + n[:2]
        else:
            k = p[0] + _first_internal_vowel(p) + m[0] + n[0]
        k = k.ljust(4, "X")[:4]
        for v in _enie_variants(k):
            v2 = v[:3] + "X" if v in RFC_BLACKLIST else v
            if v2 not in out:
                out.append(v2)
    return out


def _fx(s: str) -> str:
    return re.sub(r"[^A-Z]", "X", s.replace("Ñ", "X"))


def curp_keys(parts: Dict[str, Optional[str]]) -> List[Dict[str, str]]:
    """Clave de 4 letras de la CURP y sus 3 consonantes internas (posiciones 14 a 16)."""
    p = _fx(_first(_significant(parts.get("paterno") or "")))
    materno = parts.get("materno")
    m = _fx(_first(_significant(materno))) if materno else ""
    out: List[Dict[str, str]] = []
    for n0 in _given_options(parts.get("nombres") or ""):
        n = _fx(n0)
        if not p or not n:
            continue
        key = p[0] + _first_internal_vowel(p) + (m[0] if m else "X") + n[0]
        if key in CURP_BLACKLIST:
            key = key[0] + "X" + key[2:]
        consonants = _first_internal_consonant(p) + (_first_internal_consonant(m) if m else "X") + \
            _first_internal_consonant(n)
        out.append({"key": key, "consonants": consonants})
    return out


PM_STOP = {"EL", "LA", "LOS", "LAS", "DE", "DEL", "Y", "E", "EN", "CON", "PARA", "POR", "AL", "A", "SU", "SUS",
           "COMPAÑIA", "COMPANIA", "CIA", "SOCIEDAD", "SOC", "COOPERATIVA", "COOP", "THE", "OF", "AND", "CO", "MC",
           "MAC", "VON", "VAN"}

# Mismas fuentes que el BFF; se usan sin el \b inicial y final, igual que allá.
_LEGAL_FORM_SOURCES = [
    r"SOCIEDAD ANONIMA PROMOTORA DE INVERSION", r"SOCIEDAD ANONIMA BURSATIL", r"SOCIEDAD ANONIMA",
    r"SOCIEDAD DE RESPONSABILIDAD LIMITADA", r"SOCIEDAD POR ACCIONES SIMPLIFICADA", r"SOCIEDAD CIVIL",
    r"ASOCIACION CIVIL", r"SOCIEDAD COOPERATIVA", r"SOCIEDAD EN COMANDITA( SIMPLE| POR ACCIONES)?",
    r"DE CAPITAL VARIABLE", r"SOCIEDAD FINANCIERA DE OBJETO MULTIPLE", r"ENTIDAD (NO )?REGULADA",
    r"INSTITUCION DE BANCA MULTIPLE",
    r"S ?A ?P ?I", r"S ?A ?B", r"S ?A ?S", r"S ?DE ?R ?L", r"S ?EN ?C( ?S| ?POR ?A)?", r"DE ?C ?V",
    r"S ?C ?L", r"S ?C ?S", r"SOFOM", r"E ?N ?R", r"S ?A", r"S ?C", r"A ?C", r"I ?A ?P", r"A ?B ?P",
]
_LEGAL_TAILS = [re.compile(r"(?:\s|^)" + src + r"\s*$") for src in _LEGAL_FORM_SOURCES]


def strip_legal_form(name: str) -> str:
    """Razón social sin forma jurídica («S.A. de C.V.», «S. de R.L.», etc.)."""
    s = _SPACES.sub(" ", re.sub(r"[.,]", " ", strip_accents(name).upper())).strip()
    changed = True
    while changed:
        changed = False
        for tail in _LEGAL_TAILS:
            if tail.search(s):
                s = tail.sub("", s, count=1).strip()
                changed = True
    return s


_ACRONYM_GAP = re.compile(r"\b([A-Z])\s(?=[A-Z]\b)", re.ASCII)


def _key_from(w: List[str]) -> str:
    if not w:
        return ""
    if len(w) >= 3:
        k = w[0][0] + w[1][0] + w[2][0]
    elif len(w) == 2:
        k = w[0][0] + w[1][:2]
    else:
        k = w[0][:3]
    return k.ljust(3, "X")[:3]


def rfc_company_keys(company_name: str) -> List[str]:
    """Clave de 3 letras del RFC de persona moral. Devuelve variantes (con y sin palabras genéricas)."""
    base = strip_legal_form(company_name)
    # Siglas con puntos («I.B.M.») cuentan como palabras de una letra.
    if "." in strip_accents(company_name).upper():
        toks = clean_name(_ACRONYM_GAP.sub(r"\1 ", base)).split(" ")
    else:
        toks = clean_name(base).split(" ")
    out: List[str] = []
    for w in ([t for t in toks if t and t not in PM_STOP], [t for t in toks if t]):
        k = _key_from(w)
        if k:
            for v in _enie_variants(k):
                if v not in out:
                    out.append(v)
    return out
