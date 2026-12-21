"""Token-level proper-name specialist. Inference uses no gold annotations."""

import json

from corpus import MODELS as ROOT

# Homographs require an explicit contextual cue.
AMB = set(
    "حسن أمل نور سعيد كريم علي عمر أنس أمين عزيز بشرى هدى صفاء ندى حنان بيان محمدة رضا إيمان حلم حياة آدم أسماء ورد جمال أمان سلام ناصر فارس طارق خليل خالد ناصر محمود سليم فاس عمان العين لبنان".split()
)
PERSON = set(
    "السيد السيدة الطالب الطالبة الأستاذ الأستاذة المهندس المهندسة الدكتور الدكتورة الباحث الباحثة الطفل الطفلة المعلم المعلمة الطبيب الطبيبة زميلي صديقي أخي أختي اسمي".split()
)
VERBS = set(
    "زار زارت ذهب ذهبت سافر سافرت اجتمع اجتمعت التقى التقت خرج خرجت حضر حضرت شارك شاركت استقبل استقبلت كتب كتبت قرأ قرأت درس درست وصل وصلت عاد عادت غادر غادرت قال قالت يلعب تلعب يدرس تدرس يسكن تسكن يعمل تعمل فاز فازت رأيت قابلت سلمت تحدث تحدثت".split()
)
LOC = set(
    "في إلى من نحو مدينة قرية مطار ميناء عاصمة إقليم محافظة جامعة محطة جهة شمال جنوب شرق غرب".split()
)


# Réunir les indices de forme, de contexte et de présence dans le lexique.
def features(ws, i, lex):
    w = ws[i]
    left = ws[i - 1] if i else "^"
    right = ws[i + 1] if i + 1 < len(ws) else "$"
    yield "known=" + str(w in lex)
    yield "length=" + str(min(len(w), 8))
    yield "word=" + w
    yield "left=" + left
    yield "right=" + right
    yield "l2=" + (ws[i - 2] if i >= 2 else "^")
    yield "placecue=" + str(left in LOC)
    yield "personcue=" + str(left in PERSON | VERBS or right in VERBS)
    yield "initial=" + str(i == 0)
    for n in (1, 2, 3):
        yield "p=" + w[:n]
        yield "s=" + w[-n:]
    yield "next=" + right[:2]
    yield "prev=" + left[-2:]


class Names:
    def __init__(self):
        d = json.loads((ROOT / "names.json").read_text(encoding="utf8"))
        self.lex = set(d["lex"])
        self.geo = set(d["geo"])
        self.w = d["weights"]
        self.b = d["bias"]

    def score(self, ws, i):
        return self.b + sum(self.w.get(key, 0.0) for key in features(ws, i, self.lex))

    def cue(self, ws, i):
        w = ws[i]
        l = ws[i - 1] if i else ""
        r = ws[i + 1] if i + 1 < len(ws) else ""
        return l in LOC if w in self.geo else l in PERSON | VERBS or r in VERBS

    # Éviter de segmenter un nom probable comme un préfixe suivi d’un mot.
    def protect(self, ws, i):
        w = ws[i]
        return (
            w in self.lex
            and (w not in AMB or self.cue(ws, i))
            and self.score(ws, i) > 0
        )

    # Évaluer chaque candidat en tenant compte des mots voisins.
    def apply(self, ws, tags):
        result = list(tags)
        for i, (w, t) in enumerate(zip(ws, tags, strict=True)):
            if t not in ("NOUN", "X", "ADJ", "PROPN", "VERB"):
                continue
            if w in AMB and not self.cue(ws, i):
                continue
            if t in ("VERB", "ADJ") and not self.cue(ws, i):
                continue
            if self.protect(ws, i) or (
                t == "X" and self.cue(ws, i) and self.score(ws, i) > 2
            ):
                result[i] = "PROPN"
        return result
