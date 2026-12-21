"""Trainable Arabic clitic segmentation. No POS prediction; no Test/PUD access."""

import hashlib
import json
import math
import re
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from formes import groups, learn, normalize, split_word

IDENTITY = ("", "", (), "", "", ())
MIN_SUPPORT = 2
MIN_ANCHOR = 2


# Décrire la transformation entre une forme de surface et ses segments.
def get_rule(w, parts):
    if parts == (w,):
        return IDENTITY
    best = None
    for i, p in enumerate(parts):
        a, b, n = SequenceMatcher(None, w, p, autojunk=False).find_longest_match()
        k = (n, -i, -a, -b)
        if best is None or k > best[0]:
            best = (k, i, a, b, n)
    _, i, a, b, n = best
    if n < MIN_ANCHOR:
        return None
    return (
        w[:a],
        w[a + n :],
        parts[:i],
        parts[i][:b],
        parts[i][b + n :],
        parts[i + 1 :],
    )


def apply(w, r):
    a, b, pre, p, s, post = r
    if r == IDENTITY:
        return (w,), w
    if (
        not w.startswith(a)
        or not w.endswith(b)
        or len(w) < len(a) + len(b) + MIN_ANCHOR
    ):
        return None
    core = w[len(a) : len(w) - len(b) if b else None]
    stem = p + core + s
    return pre + (stem,) + post, stem


def rid(r):
    return json.dumps(r, ensure_ascii=False, separators=(",", ":"))


def build_stats(lex):
    supports = Counter()
    freq = Counter()
    words = Counter()
    standalone = Counter()
    for w, vs in lex.items():
        seen = set()
        for p, n in vs.items():
            r = get_rule(w, p)
            if r is not None:
                seen.add(r)
                freq[r] += n
            for t in p:
                words[t] += n
            if p == (w,):
                standalone[w] += n
        supports.update(seen)
    rules = sorted(
        (r for r, n in supports.items() if n >= MIN_SUPPORT and r != IDENTITY), key=rid
    )
    return (rules, supports, freq, words, standalone)


# Énumérer les découpages possibles à partir des statistiques apprises.
def candidates(w, stats):
    rules, supports, freq, words, standalone = stats
    # Non-Arabic strings: conservative identity only, learnt dictionary remains available.
    can_split = bool(re.fullmatch(r"[\u0621-\u064a\u066e-\u06d3\u06fa-\u06fc]+", w))
    result = {(w,): (IDENTITY, w)}
    if can_split:
        for r in rules:
            x = apply(w, r)
            if x is None:
                continue
            p, st = x
            if p not in result or (supports[r], freq[r]) > (
                supports[result[p][0]],
                freq[result[p][0]],
            ):
                result[p] = (r, st)
    return [(p, r, st) for p, (r, st) in result.items()]


def features(w, p, r, stem, stats):
    rules, supports, freq, words, standalone = stats
    a, b, pre, head, tail, post = r
    name = rid(r)
    identity = p == (w,)
    f = {
        "rule=" + name: 1.0,
        "identity": float(identity),
        "len_word": len(w) / 10.0,
        "len_stem": len(stem) / 10.0,
        "n_parts": float(len(p)),
        "stem_ratio": len(stem) / max(1, len(w)),
        "rule_support": math.log1p(supports[r]),
        "rule_count": math.log1p(freq[r]),
        "stem_freq": math.log1p(words[stem]),
        "stem_alone": math.log1p(standalone[stem]),
        "stem_known": float(stem in words),
        "stem_seen_alone": float(stem in standalone),
        "all_parts_known": float(all(t in words for t in p)),
        "min_part_freq": math.log1p(min(words[t] for t in p)),
        "whole_word_freq": math.log1p(words[w]),
        "whole_word_known": float(w in words),
        "stemfreq_by_rule=" + name: math.log1p(words[stem]),
        "alone_by_rule=" + name: math.log1p(standalone[stem]),
        "stemknown_by_rule=" + name: float(stem in words),
        "len_by_rule=" + name: len(stem) / 10.0,
    }
    # Character context shared across rules and within candidate rule.
    for n in (1, 2, 3):
        for label, v in [
            ("wp", w[:n]),
            ("ws", w[-n:]),
            ("sp", stem[:n]),
            ("ss", stem[-n:]),
        ]:
            f[label + "=" + v] = 1.0
            f[name + "|" + label + "=" + v] = 1.0
    for n in (
        "stem_freq",
        "stem_alone",
        "whole_word_freq",
        "all_parts_known",
        "len_stem",
    ):
        f[("id_" if identity else "split_") + n] = f[n]
    return f


def score(f, model):
    coef = model["coef"]
    return model["bias"] + sum(coef.get(k, 0.0) * v for k, v in f.items())


# Ordonner les hypothèses selon le score du modèle de segmentation.
def ranked(w, stats, model):
    result = [
        (score(features(w, p, r, st, stats), model), p)
        for p, r, st in candidates(w, stats)
    ]
    result.sort(key=lambda t: (-t[0], len(t[1]), t[1]))
    baseline = next(s for s, p in result if p == (w,))
    return result[0][1], result[0][0] - baseline


def predict(w, lex, stats, model):
    w = normalize(w)
    if w in lex:
        return split_word(w, lex)
    p, margin = ranked(w, stats, model)
    return p if margin >= model["margin"] else (w,)


class Segmenter:
    def __init__(self, train, model):
        train = Path(train)
        self.model = json.loads(Path(model).read_text(encoding="utf8"))
        if hashlib.sha256(train.read_bytes()).hexdigest() != self.model["train_sha256"]:
            raise ValueError("Corpus train différent du modèle de segmentation")
        self.lex = learn(groups(train))
        self.stats = build_stats(self.lex)

    def split(self, w):
        return predict(w, self.lex, self.stats, self.model)


# Identifier les unités de surface avant le traitement des clitiques.
def raw_words(text):
    return re.findall(r"\w+|[^\s\w]", normalize(text))
