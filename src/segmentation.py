"""Conservative surface rules. No reference tags or test-set lookup."""

import re
from functools import lru_cache

from contexte import GEO, TRAVEL
from noms import LOC, PERSON
from segmenter import raw_words

NOUNS = set(
    "هاتف معطف دفتر قميص كتاب قلم مفتاح مفاتيح حاسوب جواز محفظة حقيبة سيارة نظارة رسالة ساعة يد منزل بيت مكتب جهاز عنوان بطاقة حذاء صديق أخ أخت زميل صورة تذكرة رقم عمل طريق موعد درس طعام مال باب نافذة حساب ملف مشكل تقرير رأي قرار مشروع إجابة سؤال دراجة مدرسة جامعة سرير مقعد كوب كرسي سترة سيارة لوح مصباح سوار وشاح".split()
)
SUFFIX = ("هما", "كما", "ها", "هم", "هن", "كم", "نا", "كن", "ه", "ك", "ي")
PLACE = GEO | {"إلى", "نحو", "من", "في", "عبر", "قرب", "ضواحي", "بجوار", "وسط"}


# Réexaminer la découpe proposée à la lumière des mots voisins.
def change(ctx, ws, i, base):
    w = ws[i]
    if len(w) < 4 or not re.fullmatch("[ء-ي]+", w):
        return base, ""
    left = ws[i - 1] if i else ""
    right = ws[i + 1] if i + 1 < len(ws) else ""
    freq = lambda x: ctx.freq.get(x, {})
    known = ctx.known(w)
    if (
        len(base) == 2
        and base[0] in ("ب", "و", "ل", "ف")
        and "".join(base) == w
        and not w[1:].startswith("ال")
    ):
        # An unattested remainder after a geographical cue is weak evidence for a clitic.
        if (
            left in PLACE
            and len(w) >= 5
            and not freq(base[1])
            and not ctx.known(base[1])
            and w not in ctx.seg.lex
        ):
            return (w,), "lieu_possible"
        if (
            known
            and not ctx.known(base[1])
            and (
                left in PERSON
                or (
                    i == 1
                    and right.startswith("ال")
                    and (freq(left).get("VERB", 0) or left.endswith("ت"))
                )
            )
        ):
            return (w,), "nom_possible"
    if base != (w,) or known:
        return base, ""
    if w.startswith(("بال", "وال", "فال", "كال")) and len(w) >= 6 and not freq(w):
        return (w[0], w[1:]), "prefixe_article"
    if (
        w.startswith("لل")
        and len(w) >= 5
        and not freq(w)
        and freq("ا" + w[1:]).get("NOUN", 0)
    ):
        return ("ل", "ا" + w[1:]), "contraction"
    if w.startswith("ال") or left in PERSON or left in TRAVEL:
        return base, ""
    for suf in SUFFIX:
        if not w.endswith(suf):
            continue
        stem = w[: -len(suf)]
        if len(stem) < 3:
            continue
        choices = [stem]
        if stem.endswith("ت"):
            choices.append(stem[:-1] + "ة")
        for x in choices:
            f = freq(x)
            familiar = x in NOUNS
            if not familiar and (
                f.get("NOUN", 0) < 3 or f.get("NOUN", 0) < sum(f.values()) * 0.75
            ):
                continue
            if freq(w) and not (
                familiar
                and freq(w).get("ADJ", 0) == sum(freq(w).values())
                and i
                and freq(left).get("VERB", 0)
            ):
                continue
            if suf == "ي" and not familiar:
                continue
            if (
                suf in ("ه", "نا")
                and not familiar
                and not (left in LOC or freq(left).get("VERB", 0))
            ):
                continue
            if i == 0 and not familiar:
                continue
            return (x, suf), "possessif"
    return base, ""


class Segmentation:
    def __init__(self, ctx):
        self.ctx = ctx
        self.split = lru_cache(maxsize=50000)(ctx.seg.split)

    def pair(self, text):
        ws = raw_words(text)
        old = []
        new = []
        changes = []
        for i, w in enumerate(ws):
            left = ws[i - 1] if i else ""
            # Conserver en un seul morceau les formes protégées par le lexique des noms.
            p = (w,) if self.ctx.wiki.protect(ws, i) else tuple(self.split(w))
            if (
                len(p) == 2
                and p[0] in ("و", "ل", "ب")
                and len(w) >= 5
                and "".join(p) == w
            ):
                if (
                    left in GEO
                    and w not in self.ctx.seg.lex
                    and p[1] not in self.ctx.seg.lex
                ):
                    p = (w,)
                elif (
                    left in ("نحو", "إلى", "من")
                    and self.ctx.known(w)
                    and w not in self.ctx.seg.lex
                    and not self.ctx.known(p[1])
                ):
                    p = (w,)
            # Garder la justification si le contexte modifie la proposition initiale.
            after, why = change(self.ctx, ws, i, p)
            if after != p:
                changes.append((i + 1, w, " ".join(p), " ".join(after), why))
            old.extend(p)
            new.extend(after)
        return tuple(old), tuple(new), changes
