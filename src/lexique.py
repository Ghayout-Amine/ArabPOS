import numpy as np

from corpus import MODELS as D


# Décrire la forme et la position utilisées par le filtre lexical.
def feats(w, i):
    v = w[i]
    yield "mot=" + v
    yield "mot=" + v
    yield "len=" + str(min(9, len(v)))
    if i == 0:
        yield "initial"
    for j in (-2, -1, 0, 1, 2):
        k = i + j
        prefix = str(j) + "/"
        if not 0 <= k < len(w):
            yield prefix + "limite"
            continue
        a = w[k]
        if j:
            yield prefix + a
        for n in (1, 2):
            yield prefix + "p" + a[:n]
            yield prefix + "s" + a[-n:]


class Filter:
    def __init__(self, name):
        with np.load(D / (name + ".npz"), allow_pickle=False) as m:
            self.voc = dict(zip(m["terms"].tolist(), m["coef"].T))
            self.labels = m["labels"].tolist()
            self.bias = m["bias"]

    # Réviser localement la séquence issue du décodage statistique.
    def apply(self, words, tags):
        out = list(tags)
        for i, t in enumerate(tags):
            if t not in ["NOUN", "VERB", "X"]:
                continue
            z = self.bias.copy()
            for f in feats(words, i):
                if f in self.voc:
                    z += self.voc[f]
            a, b = z.argsort()[-2:]
            candidate = self.labels[b]
            if z[b] < 0 or z[b] - z[a] < 2:
                continue
            if candidate == "PROPN" and t in ("X", "NOUN"):
                out[i] = candidate
            if i == 0 and {candidate, t} == {"NOUN", "VERB"}:
                out[i] = candidate
        return out
