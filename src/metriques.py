"""Exact-form LCS alignment, independent of UPOS labels, after common normalization."""

from collections import Counter

from corpus import TAGS
from segmenter import normalize


# Aligner les formes par plus longue sous-séquence commune, indépendamment des étiquettes.
def lcs_align(a, b):
    n, m = len(a), len(b)
    # La cellule (i, j) contient la longueur optimale pour les deux suffixes.
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            d[i][j] = (
                1 + d[i + 1][j + 1] if a[i] == b[j] else max(d[i + 1][j], d[i][j + 1])
            )
    i = j = 0
    pairs = []
    # Reconstruire les couples de positions à comparer malgré les écarts de segmentation.
    while i < n and j < m:
        if a[i] == b[j]:
            pairs.append((i, j))
            i += 1
            j += 1
        elif d[i + 1][j] >= d[i][j + 1]:
            i += 1
        else:
            j += 1
    assert len(pairs) == d[0][0]
    return pairs


# Le micro-F1 utilise les totaux de segments prédits et de référence.
def prf(tp, pred, gold):
    return {
        "precision": tp / max(1, pred),
        "recall": tp / max(1, gold),
        "f1": 2 * tp / max(1, pred + gold),
    }


# Une phrase exacte exige un alignement complet et toutes les bonnes étiquettes.
def evaluate(items):
    gnum = pnum = matched = correct = raw_correct = sent = exact_seg = exact_pos = 0
    gtags = Counter()
    ptags = Counter()
    tp = Counter()
    edit = Counter()
    for gold, words, out in items:
        g = [normalize(w) for w, t in gold]
        p = list(map(normalize, words))
        gt = [t for w, t in gold]
        pp = out["tag"]
        raw = out["raw"]
        if (
            len(p) != len(pp)
            or len(p) != len(raw)
            or any(t not in TAGS for t in pp + raw + gt)
        ):
            raise ValueError("Tags mal alignes")
        pairs = lcs_align(g, p)
        sent += 1
        gnum += len(g)
        pnum += len(p)
        matched += len(pairs)
        gtags.update(gt)
        ptags.update(pp)
        good = sum(gt[i] == pp[j] for i, j in pairs)
        correct += good
        raw_correct += sum(gt[i] == raw[j] for i, j in pairs)
        exact_seg += g == p
        exact_pos += g == p and gt == pp
        for i, j in pairs:
            if gt[i] == pp[j]:
                tp[gt[i]] += 1
            else:
                edit[gt[i], pp[j]] += 1
    per = {
        t: dict(
            prf(tp[t], ptags[t], gtags[t]),
            support=gtags[t],
            correct=tp[t],
            predicted=ptags[t],
        )
        for t in TAGS
    }
    return dict(
        sentences=sent,
        gold_words=gnum,
        predicted_words=pnum,
        aligned_exact_words=matched,
        correct_labeled_words=correct,
        unmatched_gold=gnum - matched,
        unmatched_predicted=pnum - matched,
        segmentation=prf(matched, pnum, gnum),
        pos_brut=prf(raw_correct, pnum, gnum),
        pos_filtre=prf(correct, pnum, gnum),
        macro_f1=sum(v["f1"] for v in per.values()) / len(TAGS),
        accuracy_on_aligned=correct / max(1, matched),
        exact_seg_sentences=exact_seg,
        exact_pos_sentences=exact_pos,
        per_tag=per,
        top_aligned_confusions=[(a, b, n) for (a, b), n in edit.most_common(10)],
    )
