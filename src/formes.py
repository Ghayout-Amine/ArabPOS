"""Learn reversible surface-to-word candidates from PADT train, never test."""

import re
from collections import Counter, defaultdict
from pathlib import Path


def normalize(s):
    return re.sub("[ـً-ٰٟ]", "", s)


# Lire les groupes de mots et leurs découpages dans le corpus.
def groups(path):
    """CoNLL-U orthographic groups, NOT arbitrary raw text alignment."""
    for block in re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8").strip()):
        tokens = {}
        ranges = {}
        for line in block.splitlines():
            if line.startswith("#"):
                continue
            f = line.split("\t")
            if len(f) != 10:
                raise ValueError("CoNLL-U invalide")
            if f[0].isdigit():
                tokens[int(f[0])] = f[1]
            elif re.fullmatch(r"\d+-\d+", f[0]):
                a, b = map(int, f[0].split("-"))
                ranges[a] = (b, f[1])
        out = []
        i = 1
        while i <= len(tokens):
            if i in ranges:
                b, w = ranges[i]
                out.append((w, tuple(tokens[j] for j in range(i, b + 1))))
                i = b + 1
            else:
                out.append((tokens[i], (tokens[i],)))
                i += 1
        if out:
            yield out


# Construire le lexique des découpages observés pendant l’apprentissage.
def learn(rows):
    lex = defaultdict(Counter)
    for row in rows:
        for w, parts in row:
            lex[normalize(w)][tuple(map(normalize, parts))] += 1
    return lex


def split_word(w, lex):
    variants = lex.get(normalize(w))
    if not variants:
        return (normalize(w),)
    return min(variants, key=lambda p: (-variants[p], len(p), p))
