"""Décodage statistique, contexte puis analyse morphologique."""

import json

import numpy as np
import torch

from corpus import MODELS, TAGS
from lexique import Filter
from prudence import compare
from regles import propose
from viterbi import Fusion


def contextualiser(brut, vit, candidats, probabilites, seuil):
    sortie = []
    for i, (b, v, c) in enumerate(zip(brut, vit, candidats, strict=True)):
        # Prendre la probabilité de la classe brute, avant les corrections.
        confiance = probabilites[i, TAGS.index(b)]
        # Protéger un adjectif reconnu par les deux méthodes face à un nom propre possible.
        if b == v == "ADJ" and c == "PROPN":
            c = "ADJ"
        # Le seuil dépend du couple encodeur et classifieur.
        elif b == "PROPN" and confiance >= seuil and v in ("NOUN", "X", "ADJ", "PROPN"):
            c = b
        # Éviter de remplacer un nom ou un verbe très probable par un nom propre.
        elif c == "PROPN" and b == v and b in ("NOUN", "VERB") and confiance >= 0.95:
            c = b
        # Pour une ambiguïté nom/verbe, donner priorité à une prédiction brute très confiante.
        elif b != v and c == v and {b, v} == {"NOUN", "VERB"} and confiance >= 0.98:
            c = b
        sortie.append(c)
    return sortie


class Filtrage:
    def __init__(self, ctx, analyseur):
        self.ctx = ctx
        self.analyseur = analyseur
        self.local = Filter("enrichi")
        self.fusion = Fusion(
            json.loads((MODELS / "hmm.json").read_text(encoding="utf8"))
        )
        self.config = json.loads((MODELS / "filtre.json").read_text(encoding="utf8"))

    def appliquer(self, mots, scores, params):
        # 1. Prédiction indépendante par segment.
        prob = torch.from_numpy(scores).softmax(dim=1).numpy()
        brut = [TAGS[j] for j in prob.argmax(axis=1)]
        # 2. Meilleure séquence selon les transitions et le lexique.
        # Scores du réseau, du lexique et des règles, alignés sur les mêmes segments.
        q, x, r = self.fusion.prepare(mots, scores * params["scale"])
        if self.config["adaptive"]:
            # Plus le réseau est confiant, moins le lexique pèse dans la décision.
            x *= 1.5 - np.exp(q.max(1, keepdims=True))
        indices = self.fusion.decode((q, x, r), self.config["weights"])
        vit = [TAGS[j] for j in indices]
        # 3. Contexte et protection des prédictions très confiantes.
        # Appliquer les indices locaux puis les indices de noms de lieux.
        candidats = self.ctx.wiki.apply(mots, self.local.apply(mots, vit))
        tags = contextualiser(brut, vit, candidats, prob, params["threshold"])
        # 4. AlKhalil et règles. Un mot peut devenir plusieurs segments.
        _, morph, audit = compare(mots, brut, tags, self.analyseur, self.ctx)
        # Tester les règles finales sur les segments déjà révisés par la morphologie.
        actions = propose(morph, self.analyseur)
        changements = {i: p for i, _, _, p in actions}
        # Aplatir les remplacements en conservant chaque segment sans proposition.
        final = [
            pair for i, old in enumerate(morph) for pair in changements.get(i, [old])
        ]
        # Le journal décrit les interventions successives, y compris celles annulées ensuite.
        notes = []
        for w, b, v, c in zip(mots, brut, vit, tags, strict=True):
            if b != v:
                notes.append([w, b, v, "viterbi"])
            if v != c:
                notes.append([w, v, c, "contexte"])
        for _, w, _, t, fmt, why, state in audit:
            if state == "accepte":
                notes.append([w, t, fmt, why])
        for i, _, why, p in actions:
            notes.append([*morph[i], " ".join(w + "/" + t for w, t in p), why])
        return dict(
            brut=list(zip(mots, brut)),
            viterbi=list(zip(mots, vit)),
            contexte=list(zip(mots, tags)),
            morphologie=morph,
            hybride=final,
            notes=notes,
        )
