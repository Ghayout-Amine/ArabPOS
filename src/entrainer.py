"""Réapprentissage facultatif des têtes. Les poids livrés restent intacts."""

import csv
import sys

import numpy as np
import torch

from corpus import ROOT, split_data, words_of
from pipeline import encoder
from tagger import Data, adapt, fit


def main(name):
    torch.set_num_threads(4)
    encode = encoder(name)
    # Isoler les nouveaux poids pour préserver ceux de la démonstration.
    out = ROOT / "entrainement" / name
    out.mkdir(parents=True, exist_ok=True)

    def dataset(rows):
        words = words_of(rows)
        # Encoder les phrases par groupes de 48 puis réunir les représentations.
        features = np.concatenate(
            [encode(words[i : i + 48]) for i in range(0, len(words), 48)]
        )
        return Data(features, words, rows)

    # Préparer séparément apprentissage et validation.
    train, dev = map(dataset, [split_data("train"), split_data("dev")])
    with (ROOT / "data/ajouts.tsv").open(encoding="utf8") as f:
        # Le TSV fournit une segmentation et une étiquette par segment supplémentaire.
        extra = dataset(
            [
                list(zip(r["segmentation"].split(), r["upos"].split(), strict=True))
                for r in csv.DictReader(f, delimiter="\t")
            ]
        )
    for kind in ("MLP", "BiLSTM"):
        # Entraîner chaque tête sur PADT et retenir sa meilleure époque.
        base, _ = fit(kind, train, dev, out / (kind + "_base.pt"))
        # Arrondir le nombre de lots de 32 exemples au supérieur.
        final = adapt(base, train, extra, (len(extra.words) + 31) // 32)
        torch.save({"weights": final.state_dict()}, out / (kind + ".pt"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "CAMeLBERT")
