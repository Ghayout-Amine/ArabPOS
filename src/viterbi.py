"""Décodage log-linéaire sur les scores du classifieur."""

import re

import numpy as np

from corpus import TAGS


def viterbi(local, start, tr, end):
    # Initialiser chaque chemin avec le coût de début et le score du premier segment.
    best = start + local[0]
    back = []
    for row in local[1:]:
        # Chaque case (i, j) combine le meilleur chemin arrivant en i et la transition vers j.
        paths = best[:, None] + tr
        # Mémoriser le prédécesseur gagnant de chaque étiquette possible.
        back.append(paths.argmax(axis=0))
        # Ajouter le score local après avoir choisi le meilleur prédécesseur.
        best = paths.max(axis=0) + row
    # La transition de fin départage les chemins complets.
    path = [int((best + end).argmax())]
    # Remonter les prédécesseurs du dernier segment au premier.
    for b in reversed(back):
        path.append(int(b[path[-1]]))
    # Restituer les indices dans l’ordre du texte.
    return path[::-1]


def logprob(x):
    # Soustraire le maximum évite les débordements de l’exponentielle.
    z = x - x.max(axis=-1, keepdims=True)
    return z - np.log(np.exp(z).sum(axis=-1, keepdims=True))


class Fusion:
    def __init__(self, m):
        self.lex = m["lex"]
        counts = np.array(
            [
                [m["trans"].get(a, {}).get(b, 0) for b in TAGS + ["$"]]
                for a in ["^"] + TAGS
            ]
        )
        # Le lissage de 0,5 laisse une probabilité aux transitions absentes du train.
        p = logprob(np.log(counts + 0.5))
        # Isoler les transitions de début, internes et de fin.
        self.edges = (p[0, :-1], p[1:, :-1], p[1:, -1])

    def prepare(self, words, logits):
        q = np.asarray(logits, dtype=float)
        # Chaque segment doit avoir exactement 17 scores finis.
        if not words or q.shape != (len(words), 17) or not np.isfinite(q).all():
            raise ValueError("Logits invalides ou mal alignés")
        lex = np.zeros_like(q)
        rules = np.zeros_like(q)
        for i, w in enumerate(words):
            c = self.lex.get(w, {})
            # Un mot absent du lexique conserve des scores lexicaux uniformes.
            if c:
                lex[i] = np.log([c.get(t, 0) + 0.5 for t in TAGS])
            # Ajouter des bonus locaux sans imposer une étiquette.
            if re.fullmatch(r"[،؛؟!.,:()«»…]+", w):
                rules[i, TAGS.index("PUNCT")] = 4
            elif w.isdecimal():
                rules[i, TAGS.index("NUM")] = 4
            elif i and words[i - 1] in ("لم", "لن"):
                rules[i, TAGS.index("VERB")] = 1
                rules[i, TAGS.index("AUX")] = 0.5
        return logprob(q), logprob(lex), rules

    def decode(self, parts, weights):
        # Pondérer séparément le lexique, les règles et les transitions.
        b, g, l = weights
        q, x, r = parts
        return viterbi(q + b * x + g * r, *(l * a for a in self.edges))
