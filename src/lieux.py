import re

from formes import normalize
from noms import AMB, LOC, PERSON, ROOT, VERBS, Names, json

EXCLUDE = set(
    "مدينة بلدة قرية محافظة مقاطعة منطقة إقليم ولاية رئيس ملك أمير عبد بن ابن أبو أبي آل الله الدين دي سان نادي مطار وادي شركة دولة جمهورية الولايات المتحدة العربية المملكة الجديدة القديمة بين حتى على نحن هذا هذه الذي كان كانت بعد المدرسة الفريق العالم".split()
)


def clean(x):
    return normalize(x).strip('.,،؛:؟!«»"()[]')


# Restreindre la recherche aux formes pouvant correspondre à un lieu.
def eligible(x):
    return bool(re.fullmatch("[ء-ي]{3,15}", x)) and x not in EXCLUDE


def ft(ws, i):
    w = ws[i]
    a = ws[i - 1] if i else "^"
    b = ws[i + 1] if i + 1 < len(ws) else "$"
    yield "L=" + a
    yield "R=" + b
    yield "size=" + str(min(len(w), 9))
    yield "LP=" + a[:2]
    yield "RP=" + b[:2]
    if a in PERSON | VERBS or b in VERBS:
        yield "PERSON"
    if a in LOC:
        yield "LOC"
    for k in (1, 2, 3):
        yield "s" + w[-k:]
        yield "p" + w[:k]
    for k in range(len(w) - 1):
        yield "c" + w[k : k + 2]


class Wiki:
    def __init__(self):
        d = json.loads((ROOT / "lieux.json").read_text(encoding="utf8"))
        self.lex = d["lex"]
        self.coef = d["coef"]
        self.bias = d["bias"]
        self.common = set(d["common"])
        self.old = Names()

    def score(self, w, i):
        return self.bias + sum(self.coef.get(k, 0) for k in ft(w, i))

    def decision(self, w, i, tag=None):
        v = w[i]
        if not eligible(v) or v in self.old.lex:
            return False
        a = w[i - 1] if i else ""
        b = w[i + 1] if i + 1 < len(w) else ""
        cue = a in LOC | PERSON | VERBS or b in VERBS
        n = self.lex.get(v, 0)
        s = self.score(w, i)
        if v in self.common or v in AMB:
            return bool(n >= 3 and cue and s >= 1.5 and tag in ("X", "NOUN"))
        if tag is None:
            return bool(n and (cue or n >= 3) and s >= 0)
        if tag not in ("X", "NOUN", "ADJ"):
            return False
        if n:
            return bool((cue or tag == "X" or n >= 3) and s >= (-1 if n >= 2 else 0))
        return bool(tag == "X" and cue and s >= 2.5 and not v.startswith("ال"))

    # Décider si un toponyme possible doit rester intact pendant la segmentation.
    def protect(self, w, i):
        return self.old.protect(w, i) or self.decision(w, i)

    # Combiner les indices géographiques et les prédictions précédentes.
    def apply(self, w, t):
        r = self.old.apply(w, t)
        for i, v in enumerate(w):
            if self.decision(w, i, r[i]):
                r[i] = "PROPN"
            # Do not force an adjective to a personal name after a common noun alone.
            if (
                v in AMB
                and t[i] == "ADJ"
                and i
                and w[i - 1] in PERSON
                and (i + 1 == len(w) or w[i + 1] in ".؟!")
            ):
                r[i] = "ADJ"
        return r
