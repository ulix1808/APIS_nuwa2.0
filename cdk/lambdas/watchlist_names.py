"""
Name and ID rules of the early-warning list match (same rules as the BFF entity matcher).

Names:
- Organizations (PM) compare without legal forms anywhere in the name ("S.A. de C.V.", "S.P.R. de R.L.",
  "Institución de Banca Múltiple", glued "SA DE CV") and without connectors, so the entity "Green
  Agropacific" is "GREEN AGROPACIFIC S.P.R. DE R.L. DE C.V.". Port of companyIdentityKey
  (b_CvPklPEoxLx/lib/entity-aliases.ts).
- People (PF) compare by name tokens in any order ("Liliana Cisneros Tapia" = "CISNEROS TAPIA, Liliana").
- Every token of the searched name must be in the list name (each one once). The list name may have more
  words. One letter of difference (one edit in one token of 5+ letters) is a probable match, not exact.

IDs:
- Values compare upper case, letters and digits only.
- A person's RFC without homoclave (10 chars) matches the full RFC (13); the same for companies (9 / 12).
- A CURP and an RFC of the same person share their first 10 characters; that alone is not proof (two
  people can share initials and birth date), so it only confirms when the name also matches.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Iterable

import nuwa_ids
from identifier_rule import IdCheck, compare_subject_identifier

# Trailing legal forms, longest first ("Control" keeps its "co": only whole trailing words).
_LEGAL_SUFFIXES = (
    "s p r de r l de c v",
    "s p r de r i de c v",
    "s p r de r l",
    "s p r de r i",
    "s a p i b de c v",
    "s a p i de c v",
    "s a b de c v",
    "s de r l de c v",
    "s a de c v",
    "s en c por a",
    "s en c",
    "s a p i b",
    "s a p i",
    "s a b",
    "s a s",
    "s a c",
    "s a a",
    "s a",
    "s c s",
    "s c l",
    "s de r l",
    "s p r",
    "s r l",
    "e i r l",
    "de c v",
    "s c",
    "a c",
    "c v",
    "ltda",
    "limitada",
    "spa",
    "inc",
    "llc",
    "ltd",
    "corp",
    "corporation",
    "company",
    "co",
)

_GLUED_LEGAL_TOKENS = {
    "sapib": "s a p i b",
    "sapi": "s a p i",
    "spr": "s p r",
    "sab": "s a b",
    "sas": "s a s",
    "sac": "s a c",
    "saa": "s a a",
    "scs": "s c s",
    "scl": "s c l",
    "srl": "s r l",
    "eirl": "e i r l",
    "ltda": "ltda",
    "limitada": "limitada",
    "sa": "s a",
    "sc": "s c",
    "ac": "a c",
    "cv": "c v",
    "rl": "r l",
}

_INTERIOR_LEGAL_FORMS = (
    "sociedad anonima promotora de inversion de capital variable",
    "sociedad anonima bursatil de capital variable",
    "sociedad anonima de capital variable",
    "promotora de inversion de capital variable",
    "sociedad de responsabilidad limitada",
    "sociedad de produccion rural",
    "institucion de banca multiple",
    "institution de banca multiple",
    "sociedad financiera de objeto multiple",
    "entidad no regulada",
    "sociedad anonima",
    "sociedad civil",
    "asociacion civil",
    "de capital variable",
    "s a p i b de c v",
    "s a p i de c v",
    "s a b de c v",
    "s de r l de c v",
    "s p r de r l de c v",
    "s a de c v",
    "s p r de r l",
    "s de r l",
    "s a p i",
    "s a b",
    "i b m",
    "sofom",
    "e n r",
    "s a",
    "s c",
    "a c",
)

_CONNECTORS = frozenset({"y", "e", "and", "de", "del", "la", "las", "los", "el", "the", "&"})

FUZZY_MIN_TOKEN_LEN = 5


def normalize_text(value: str) -> str:
    """Accent-free, lower case, letters/digits and single spaces ('Ñandú, S.A.' → 'nandu s a')."""
    nfd = unicodedata.normalize("NFD", value or "")
    plain = "".join(c for c in nfd if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", plain)).strip()


def _expand_trailing_legal_tokens(normalized: str) -> str:
    tokens = normalized.split()
    index = len(tokens) - 1
    tail: list[str] = []
    while index >= 0:
        token = tokens[index]
        if token in ("de", "en", "por"):
            if not tail:
                break
            tail.insert(0, token)
            index -= 1
            continue
        expanded = _GLUED_LEGAL_TOKENS.get(token)
        if not expanded:
            break
        tail.insert(0, expanded)
        index -= 1
    if not tail:
        return normalized
    return " ".join(tokens[: index + 1] + tail)


def strip_legal_suffix(normalized: str) -> str:
    current = _expand_trailing_legal_tokens(normalized)
    changed = True
    while changed and current:
        changed = False
        for suffix in _LEGAL_SUFFIXES:
            if current == suffix or not current.endswith(" " + suffix):
                continue
            current = current[: -(len(suffix) + 1)].strip()
            changed = True
            break
    return current


def company_tokens(name: str) -> list[str]:
    """Identity words of a company: no legal forms (anywhere) and no connectors."""
    normalized = normalize_text(name)
    text = f" {strip_legal_suffix(normalized) or normalized} "
    for form in _INTERIOR_LEGAL_FORMS:
        text = text.replace(f" {form} ", " ")
    return [w for w in text.split() if w not in _CONNECTORS]


def person_tokens(name: str) -> list[str]:
    return [w for w in normalize_text(name).split() if w not in _CONNECTORS]


def name_tokens(name: str, party_type: str) -> list[str]:
    return company_tokens(name) if party_type == "organization" else person_tokens(name)


def company_identity_key(name: str) -> str:
    return "".join(company_tokens(name))


def _one_edit(a: str, b: str) -> bool:
    """True if a and b differ by exactly one insertion, deletion or substitution."""
    if a == b:
        return False
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la > lb:
        a, b, la, lb = b, a, lb, la
    i = j = 0
    edited = False
    while i < la and j < lb:
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        if edited:
            return False
        edited = True
        if la == lb:
            i += 1
        j += 1
    return True


def is_searchable(tokens: list[str], party_type: str) -> bool:
    """A lone short word ('Bajio', 'Juan') matches too much. People need name and surname."""
    if not tokens:
        return False
    if party_type == "organization":
        return len(tokens) >= 2 or len(tokens[0]) >= 6
    return len(tokens) >= 2


MIN_COVERAGE = 0.5


def match_tokens(query: list[str], candidate: list[str], *, min_coverage: float = MIN_COVERAGE) -> str | None:
    """
    People's names (companies use match_company_tokens).
    'exact': every query token is in the candidate (each once, any order).
    'fuzzy': the same with one token one letter off (tokens of 5+ letters).
    None otherwise. Compact forms also count as exact ('Mefra Fletes' = 'Mefrafletes').
    The query must cover at least min_coverage of the candidate's words: two generic words ("Servicios
    Integrales") do not match inside a long name ("Resguardo de Valores y Servicios Integrales RSVI").
    """
    if not query or not candidate:
        return None
    if "".join(query) == "".join(candidate):
        return "exact"
    if len(query) < len(candidate) * min_coverage:
        return None
    pool = list(candidate)
    missing: list[str] = []
    for token in query:
        if token in pool:
            pool.remove(token)
        else:
            missing.append(token)
    if not missing:
        return "exact"
    if len(missing) > 1:
        return None
    token = missing[0]
    if len(token) < FUZZY_MIN_TOKEN_LEN:
        return None
    for other in pool:
        if len(other) >= FUZZY_MIN_TOKEN_LEN - 1 and _one_edit(token, other):
            return "fuzzy"
    return None


def _one_token_off(a: list[str], b: list[str]) -> bool:
    """Same words (any order) except one pair one letter apart, both of 5+ letters."""
    if len(a) != len(b):
        return False
    pool = list(b)
    missing = []
    for t in a:
        if t in pool:
            pool.remove(t)
        else:
            missing.append(t)
    if len(missing) != 1 or len(pool) != 1:
        return False
    x, y = missing[0], pool[0]
    return min(len(x), len(y)) >= FUZZY_MIN_TOKEN_LEN - 1 and max(len(x), len(y)) >= FUZZY_MIN_TOKEN_LEN and _one_edit(x, y)


def match_company_tokens(query: list[str], candidate: list[str]) -> str | None:
    """
    Companies (tokens without legal forms or connectors):
    'exact'   the same words in any order, or the same compact name ("Mefra Fletes" = "MEFRAFLETES SA DE CV");
    'partial' the registered name is how the list name starts, 2+ words, covering half of it
              ("Agropecuaria Amateq" → "AGROPECUARIA AMATEQ DEL VALLE"): se propone revisar;
    'fuzzy'   the same words with one of them one letter off, 2+ words ("Green Agropasific").
    Words in another order or in the middle of a longer name do not match ("Business Group" ≠ "ANG Business
    Group", "General de Comercio" ≠ "Comercio General Glunta"); one-word names only match exactly ("Coppel" ≠
    "Copper").
    """
    if not query or not candidate:
        return None
    if sorted(query) == sorted(candidate) or "".join(query) == "".join(candidate):
        return "exact"
    if len(query) < 2:
        return None
    if len(query) < len(candidate) and candidate[: len(query)] == query and len(query) >= len(candidate) * MIN_COVERAGE:
        return "partial"
    if _one_token_off(query, candidate):
        return "fuzzy"
    return None


def normalize_id(value: str) -> str:
    nfd = unicodedata.normalize("NFD", value or "")
    plain = "".join(c for c in nfd if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Z0-9]", "", plain.upper())


_RFC_RE = re.compile(r"^[A-Z&Ñ]{3,4}\d{6}[A-Z0-9]{0,3}$")
_CURP_RE = re.compile(r"^[A-Z]{4}\d{6}[HMX][A-Z]{5}[A-Z0-9]\d$")


def looks_like_rfc(value: str) -> bool:
    return bool(_RFC_RE.match(value))


def looks_like_curp(value: str) -> bool:
    return bool(_CURP_RE.match(value))


def rfc_base(value: str) -> str:
    """RFC without homoclave: 10 chars for people (4 letters), 9 for companies (3 letters)."""
    if not looks_like_rfc(value):
        return ""
    letters = 4 if value[3].isalpha() else 3
    return value[: letters + 6]


def same_rfc(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    base_a, base_b = rfc_base(a), rfc_base(b)
    if not base_a or base_a != base_b:
        return False
    # Equal bases and one side without homoclave: same taxpayer as far as the data tells.
    return len(a) == len(base_a) or len(b) == len(base_b)


@dataclass
class IdSet:
    """IDs of one subject or one list record, normalized. other: {(type, value)}.

    codes: (type, value) → nuwa-ids catalog code of the subject's 'Otro identificador' (e.g. CO_CC).
    countries: (type, value) → country of a list record's document, as the list writes it (e.g. 'Colombia').
    """

    rfc: set[str] = field(default_factory=set)
    curp: set[str] = field(default_factory=set)
    other: set[tuple[str, str]] = field(default_factory=set)
    codes: dict[tuple[str, str], str] = field(default_factory=dict)
    countries: dict[tuple[str, str], str] = field(default_factory=dict)

    @classmethod
    def build(
        cls,
        rfc: Iterable[str] = (),
        curp: Iterable[str] = (),
        other: Iterable[tuple] = (),
    ) -> "IdSet":
        """other: (type, value) or (type, value, {"code": ..} | {"country": ..})."""
        out = cls()
        for v in rfc:
            n = normalize_id(v)
            if n:
                out.rfc.add(n)
        for v in curp:
            n = normalize_id(v)
            if n:
                out.curp.add(n)
        for item in other:
            t, v = item[0], item[1]
            meta = item[2] if len(item) > 2 and isinstance(item[2], dict) else {}
            n = normalize_id(v)
            if not n:
                continue
            # A Mexican tax ID written as "Tax ID No." is an RFC.
            if t == "rfc" or (t == "tax_id" and looks_like_rfc(n)):
                out.rfc.add(n)
            elif t == "curp" or looks_like_curp(n):
                out.curp.add(n)
            else:
                out.other.add((t, n))
                if meta.get("code"):
                    out.codes[(t, n)] = str(meta["code"])
                if meta.get("country"):
                    out.countries[(t, n)] = str(meta["country"])
        return out

    def empty(self) -> bool:
        return not (self.rfc or self.curp or self.other)


@dataclass
class IdVerdict:
    """confirmed_by: 'rfc' | 'curp' | '<type>' when an ID proves it; conflict when an ID proves another person.

    review: RFC/CURP check that does not rule out (homoclave, check digit, RFC vs CURP): the match stays, to review.
    """

    confirmed_by: str | None = None
    conflict: bool = False
    weak_rfc_curp: bool = False  # RFC base = CURP prefix: only proof together with the name
    review: IdCheck | None = None


# Names the lists use for the countries of the nuwa-ids catalog (OFAC writes the issuing country in English).
_COUNTRY_NAMES = {
    "US": ("united states", "usa", "estados unidos"), "CA": ("canada",), "GT": ("guatemala",), "SV": ("el salvador",),
    "HN": ("honduras",), "NI": ("nicaragua",), "CR": ("costa rica",), "PA": ("panama",),
    "DO": ("dominican republic", "republica dominicana"), "CO": ("colombia",), "VE": ("venezuela",), "EC": ("ecuador",),
    "PE": ("peru",), "BO": ("bolivia",), "CL": ("chile",), "AR": ("argentina",), "UY": ("uruguay",), "PY": ("paraguay",),
    "BR": ("brazil", "brasil"), "ES": ("spain", "espana"), "GB": ("united kingdom", "uk", "reino unido"),
    "DE": ("germany", "alemania"), "FR": ("france", "francia"), "CN": ("china",), "IN": ("india",),
    "JP": ("japan", "japon"), "KR": ("korea, south", "south korea", "republic of korea", "corea del sur"),
    "AU": ("australia",), "NZ": ("new zealand", "nueva zelanda"), "MX": ("mexico",),
}


def _plain(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text or "")
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").strip().lower()


def _other_id_rules_out(code: str | None, record_country: str | None, record_value: str) -> bool:
    """Same document type, other number: it rules out only when nothing says the documents are of different kinds.

    With the catalog code of the subject's ID: a document of another country, or a number that is not valid for that
    identifier, does not rule out (a Colombian cédula against a Venezuelan one are different documents).
    """
    if not code:
        return True
    d = nuwa_ids.get_definition(code)
    if d is None:
        return True
    if record_country:
        names = _COUNTRY_NAMES.get(d.country, ())
        if names and _plain(record_country) not in names:
            return False
    try:
        return bool(nuwa_ids.validate_id(code, record_value)["validation"]["ok"])
    except Exception:  # noqa: BLE001
        return False


_REVIEW_ORDER = {"homoclave": 0, "check_digit": 1, "rfc_vs_curp": 2}


def compare_ids(subject: IdSet, record: IdSet) -> IdVerdict:
    for a in subject.rfc:
        for b in record.rfc:
            if same_rfc(a, b):
                return IdVerdict(confirmed_by="rfc")
    if subject.curp & record.curp:
        return IdVerdict(confirmed_by="curp")
    for t, v in subject.other:
        if (t, v) in record.other:
            return IdVerdict(confirmed_by=t)
    # Values typed by the user without a type ("Otro identificador") may be any record ID.
    other_values = {v for _, v in record.other}
    for t, v in subject.other:
        if t == "other" and v in other_values and len(v) >= 6:
            return IdVerdict(confirmed_by="id")

    verdict = IdVerdict()
    # RFC and CURP: the rule of 21 dic 2026 (identifier_rule, same as the BFF reports). Only another complete and
    # valid RFC or CURP rules out; homoclave, check digit and RFC vs CURP stay to review.
    reviews: list[IdCheck] = []
    for a in subject.rfc | subject.curp:
        for b in record.rfc | record.curp:
            check = compare_subject_identifier(a, b)
            if check.outcome == "other":
                verdict.conflict = True
            elif check.outcome == "review":
                reviews.append(check)
            elif check.outcome == "none" and (a in subject.rfc) != (b in record.rfc):
                # RFC vs CURP with the same first 10 characters: a hint, proof only together with the name.
                if len(rfc_base(a if a in subject.rfc else b)) == 10 and a[:10] == b[:10]:
                    verdict.weak_rfc_curp = True
    if reviews and not verdict.conflict:
        verdict.review = sorted(reviews, key=lambda c: _REVIEW_ORDER.get(c.reason or "", 9))[0]
    # Same document type, different number (two passports of different people, two cédulas…).
    for t, v in subject.other:
        if t == "other":
            continue
        for t2, v2 in record.other:
            if t2 == t and v2 != v and _other_id_rules_out(subject.codes.get((t, v)), record.countries.get((t2, v2)), v2):
                verdict.conflict = True
    if verdict.conflict:
        verdict.review = None
        verdict.weak_rfc_curp = False
    return verdict
