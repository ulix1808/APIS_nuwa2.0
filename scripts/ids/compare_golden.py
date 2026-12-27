"""Compara el port de nuwa-ids en Python contra el golden de TypeScript. Uso: python3 compare.py <lambdas> <golden>."""
import json
import sys
from collections import Counter

sys.path.insert(0, sys.argv[1])
import nuwa_ids as ids  # noqa: E402

g = json.load(open(sys.argv[2], encoding="utf-8"))


def norm(x):
    return json.loads(json.dumps(x, ensure_ascii=False))


def opts_py(o, find=False):
    out = {}
    if "countries" in o:
        out["countries"] = o["countries"]
    if "codes" in o:
        out["codes"] = o["codes"]
    if "includeInternational" in o:
        out["include_international"] = o["includeInternational"]
    if "entity" in o:
        out["entity"] = o["entity"]
    if find:
        if "contextWindow" in o:
            out["context_window"] = o["contextWindow"]
        if "includeWeak" in o:
            out["include_weak"] = o["includeWeak"]
    return out


fails = Counter()
examples = {}


def diff(kind, key, got, want):
    if norm(got) != want:
        fails[(kind, key)] += 1
        examples.setdefault((kind, key), (got, want))


for c in g["validate"]:
    diff("validate", c["in"]["code"], ids.validate_id(c["in"]["code"], c["in"]["value"]), c["out"])
for c in g["identify"]:
    diff("identify", str(c["in"]["opts"]), ids.identify(c["in"]["value"], **opts_py(c["in"]["opts"])), c["out"])
for c in g["find"]:
    diff("find", str(c["in"]["opts"]), ids.find_identifiers(c["in"]["text"], **opts_py(c["in"]["opts"], True)), c["out"])
for c in g["compare"]:
    diff("compare", c["in"]["match"]["code"], ids.compare_with_subject(c["in"]["match"], c["in"]["subject"]), c["out"])
for c in g["names"]:
    parts = ids.split_full_name(c["in"])
    diff("names", c["in"], {"parts": parts, "rfc": [ids.rfc_person_keys(p) for p in parts],
                            "curp": [ids.curp_keys(p) for p in parts]}, c["out"])
for c in g["companies"]:
    diff("companies", c["in"], ids.rfc_company_keys(c["in"]), c["out"])

total = sum(len(g[k]) for k in ("validate", "identify", "find", "compare", "names", "companies"))
print("casos", total, "diferencias", sum(fails.values()))
for (kind, key), n in fails.most_common(40):
    print(kind, key, n)
for (kind, key), (got, want) in list(examples.items())[:6]:
    print("----", kind, key)
    print("PY ", json.dumps(got, ensure_ascii=False)[:900])
    print("TS ", json.dumps(want, ensure_ascii=False)[:900])
