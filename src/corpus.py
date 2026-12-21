import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "modeles"
TAGS = "ADJ ADP ADV AUX CCONJ DET INTJ NOUN NUM PART PRON PROPN PUNCT SCONJ SYM VERB X".split()


def read_source(project, split):
    file = (
        project / "data" / ("pud/test.conllu" if split == "pud" else split + ".conllu")
    )
    rows = []
    for block in re.split(r"\n\s*\n", file.read_text(encoding="utf8").strip()):
        gold = []
        texts = []
        ids = []
        for line in block.splitlines():
            if line.startswith("# text = "):
                texts.append(line[9:])
            if line.startswith("# sent_id = "):
                ids.append(line[12:])
            f = line.split("\t")
            # Les identifiants entiers désignent les mots syntaxiques du format CoNLL-U.
            if len(f) == 10 and f[0].isdigit():
                gold.append((f[1], f[3]))
        if not gold:
            continue
        if len(texts) != 1 or len(ids) != 1 or any(t not in TAGS for w, t in gold):
            raise ValueError("Metadata CoNLL-U invalide " + split)
        rows.append((ids[0], texts[0], gold))
    if len({r[0] for r in rows}) != len(rows):
        raise ValueError("Identifiants dupliques")
    # Conserver un ordre reproductible sans modifier le générateur global.
    random.Random(42).shuffle(rows)
    return rows


def split_data(split):
    rows = [g for _, _, g in read_source(ROOT, split)]
    if split == "dev":
        # Écarter de la validation les séquences de mots déjà présentes en apprentissage.
        seen = {tuple(w for w, t in g) for g in split_data("train")}
        rows = [g for g in rows if tuple(w for w, t in g) not in seen]
    return rows


def words_of(rows):
    return [tuple(w for w, t in r) for r in rows]
