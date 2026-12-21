"""Mesure sur texte brut avec alignement des segments."""

import sys

from alkhalil import Analyzer
from corpus import ROOT, read_source
from metriques import evaluate
from pipeline import ArabPOS


def main(split, name):
    if split not in ("test", "pud"):
        raise ValueError("Corpus attendu : test ou pud")
    # Garder le processus Java ouvert pendant toute l’évaluation.
    with Analyzer() as a:
        system = ArabPOS(a)
        results = []
        for i, (_, text, gold) in enumerate(read_source(ROOT, split), 1):
            if i % 50 == 0:
                print(i, flush=True)
            # Seul le texte brut entre dans le système. La référence reste réservée à la mesure.
            results.append((gold, system.analyze(text, name)["models"]))
        for head in ("MLP", "BiLSTM"):
            for stage in ("brut", "viterbi", "hybride"):

                # Présenter la sortie de chaque étape au même évaluateur pour rendre les scores comparables.
                def items():
                    for gold, models in results:
                        words, tags = zip(*models[head][stage])
                        yield gold, words, dict(raw=tags, tag=tags)

                score = evaluate(items())
                print(
                    split,
                    name,
                    head,
                    stage,
                    round(100 * score["pos_filtre"]["f1"], 4),
                    score["exact_pos_sentences"],
                )


if __name__ == "__main__":
    main(*sys.argv[1:])
