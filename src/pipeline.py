import os
from pathlib import Path

"""Point d'entrée de l'analyse d'une phrase."""
import gc
import hashlib
import json

import numpy as np
import torch

from camelbert import Camel
from contexte import Context
from corpus import MODELS, ROOT, split_data
from filtrage import Filtrage
from lieux import Wiki
from segmentation import Segmentation
from segmenter import Segmenter
from tagger import Data, Head, predict


# Les deux encodeurs renvoient un vecteur par segment, dans l’ordre du texte.
def encoder(name):
    if name == "CAMeLBERT":
        return Camel(Path(os.environ.get("ARABPOS_BERT", MODELS / "camelbert"))).encode
    if name == "Qwen":
        from qwen import Encoder

        q = Encoder()
        return lambda sentences: q.features(sentences).numpy().astype(np.float16)
    raise ValueError("Encodeur inconnu")


class ArabPOS:
    def __init__(self, analyseur):
        torch.set_num_threads(4)
        # Le corpus fournit les découpages observés. Le fichier JSON contient les paramètres du segmentateur.
        seg = Segmenter(ROOT / "data/train.conllu", MODELS / "segmentation.json")
        ctx = Context(split_data("train"), Wiki(), seg)
        self.segmentation = Segmentation(ctx)
        # Une même couche de filtrage est utilisée pour les deux architectures.
        self.filtre = Filtrage(ctx, analyseur)
        self.params = json.loads(
            (MODELS / "parametres.json").read_text(encoding="utf8")
        )
        self.tetes = {}
        self.nom = None
        for label, params in self.params.items():
            path = MODELS / (label + ".pt")
            # Vérifier que chaque tête correspond aux paramètres de calibration associés.
            if hashlib.sha256(path.read_bytes()).hexdigest() != params["checkpoint"]:
                raise ValueError("Poids incompatibles " + label)
            model = Head(label.split("_")[1])
            model.load_state_dict(
                torch.load(path, map_location="cpu", weights_only=True)["weights"]
            )
            self.tetes[label] = model.eval()

    def analyze(self, text, name="CAMeLBERT"):
        # pair renvoie la segmentation initiale, la segmentation révisée et les changements.
        mots = list(self.segmentation.pair(text)[1])
        if not mots:
            raise ValueError("Saisissez de 1 à 100 segments.")
        # Réutiliser l’encodeur courant tant que le choix de l’utilisateur reste le même.
        if self.nom != name:
            self.nom = self.encode = None
            gc.collect()
            self.encode = encoder(name)
            self.nom = name
        # En inférence, aucune étiquette de référence n’est fournie.
        donnees = Data(self.encode([mots]), [mots])
        sorties = {}
        # Comparer les deux classifieurs sur exactement les mêmes représentations.
        for tete in ("BiLSTM", "MLP"):
            label = name + "_" + tete
            scores = predict(self.tetes[label], donnees)
            # Conserver les étapes intermédiaires pour expliquer chaque décision dans la page Analyse.
            sorties[tete] = self.filtre.appliquer(mots, scores, self.params[label])
        return dict(text=text, models=sorties)
