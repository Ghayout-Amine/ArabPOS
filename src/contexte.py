"""Rules fixed before writing the additional diagnostic sentences."""

from collections import Counter, defaultdict

# Ces mots voisins donnent des indices sur le type de nom attendu.
GEO = set(
    "مطار ميناء إقليم محافظة مدينة قرية بلدة جهة ولاية مناخ ضواحي ساحل بلدية سكان شوارع".split()
)
ROLE = set(
    "مهندس مهندسة أستاذ أستاذة معلم معلمة رئيس رئيسة مدير مديرة طبيب طبيبة طالب طالبة محام باحث باحثة ممرضة صحفي صحفية تلميذ تلميذة".split()
)
DESCR = set("أمين رئيس مدير حارس قائد عميد رئيسة مديرة مساعد مسؤول ممثل".split())
TRAVEL = set("غادر غادرت زار زارت وصل وصلت سافر سافرت اتجه اتجهت عاد عادت".split())
LINK = set(
    "رافق رافقت قابل قابلت استقبل استقبلت دعا دعت شاهد شاهدت التقى التقت".split()
)
IDEA = set(
    "اقتراح قرار رأي كتاب مكتب رسالة منزل جواب زيارة نجاح مشروع صورة سيارة حديث".split()
)


class Context:
    def __init__(self, train, wiki, seg):
        self.wiki = wiki
        self.seg = seg
        # Compter les étiquettes observées pour chaque forme dans le corpus d’apprentissage.
        self.freq = defaultdict(Counter)
        for row in train:
            for w, t in row:
                self.freq[w][t] += 1

    def known(self, v):
        return v in self.wiki.old.lex or v in self.wiki.lex
