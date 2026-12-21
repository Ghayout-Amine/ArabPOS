import copy

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from torch.nn.utils.rnn import pack_padded_sequence, pad_packed_sequence

from corpus import TAGS, words_of

EPOCHS = 5
SEED = 230


class Head(nn.Module):
    def __init__(self, kind):
        super().__init__()
        # Réduire chaque vecteur à 128 valeurs. Le dropout est actif pendant l’apprentissage.
        self.project = nn.Sequential(nn.Linear(896, 128), nn.GELU(), nn.Dropout(0.15))
        # Le BiLSTM concatène 64 valeurs par direction. Le MLP passe directement à la classification.
        self.rnn = (
            nn.LSTM(128, 64, batch_first=True, bidirectional=True)
            if kind == "BiLSTM"
            else None
        )
        # Un score non normalisé par catégorie UPOS.
        self.classifier = nn.Linear(128, len(TAGS))

    def forward(self, x, l):
        # Normaliser avant de compléter les 768 dimensions de CAMeLBERT à la largeur commune de 896.
        h = self.project(F.pad(F.layer_norm(x, (x.shape[-1],)), (0, 896 - x.shape[-1])))
        if self.rnn is not None:
            # Exclure les positions de remplissage du calcul récurrent.
            h, _ = self.rnn(
                pack_padded_sequence(h, l, batch_first=True, enforce_sorted=False)
            )
            # Reconstituer le lot à la largeur initiale pour aligner les sorties et les cibles.
            h, _ = pad_packed_sequence(h, batch_first=True, total_length=x.shape[1])
        return self.classifier(h)


class Data:
    def __init__(self, x, words, gold=None):
        self.x = x
        self.words = words
        self.lens = np.array(list(map(len, words)))
        # Les sommes cumulées délimitent chaque phrase dans la matrice des segments.
        self.off = np.r_[0, np.cumsum(self.lens)]
        if len(x) != self.off[-1] or min(self.lens) < 1:
            raise ValueError("Alignement")
        self.y = None
        if gold is not None:
            # Refuser un décalage entre les étiquettes et les mots encodés.
            if words_of(gold) != words:
                raise ValueError("Reference non alignee")
            self.y = np.array(
                [TAGS.index(t) for g in gold for w, t in g], dtype=np.int64
            )

    def batches(self, epoch=0):
        # Regrouper les phrases de longueurs voisines limite le remplissage.
        order = np.argsort(self.lens, kind="stable")
        groups = [order[i : i + 32] for i in range(0, len(order), 32)]
        if epoch:
            np.random.default_rng(SEED + epoch).shuffle(groups)
        for ids in groups:
            l = self.lens[ids]
            x = np.zeros((len(ids), max(l), self.x.shape[1]), np.float32)
            # La cible -100 est ignorée par la fonction de perte.
            y = np.full(x.shape[:2], -100, np.int64)
            for j, i in enumerate(ids):
                sl = slice(self.off[i], self.off[i + 1])
                x[j, : l[j]] = self.x[sl]
                if self.y is not None:
                    y[j, : l[j]] = self.y[sl]
            yield torch.from_numpy(x), torch.from_numpy(l), torch.from_numpy(y), ids


@torch.inference_mode()
def predict(m, d):
    out = np.empty((len(d.x), 17), np.float32)
    m.eval()
    for x, l, _, ids in d.batches():
        p = m(x, l).numpy()
        for j, i in enumerate(ids):
            # Remettre les scores dans l’ordre initial après le tri des lots.
            out[d.off[i] : d.off[i + 1]] = p[j, : d.lens[i]]
    if not np.isfinite(out).all():
        raise ValueError("Scores non finis")
    return out


def fit(kind, train, dev, path):
    torch.manual_seed(SEED)
    m = Head(kind)
    opt = torch.optim.AdamW(m.parameters(), lr=0.001, weight_decay=0.01)
    best = -1
    weights = None
    history = []
    # Reprendre les poids courants et l’état de l’optimiseur après une interruption.
    if path.exists():
        ck = torch.load(path, map_location="cpu", weights_only=True)
        history = ck["history"]
        best = ck["best"]
        weights = ck["weights"]
        m.load_state_dict(ck["current"])
        opt.load_state_dict(ck["optimizer"])
    for epoch in range(len(history) + 1, EPOCHS + 1):
        torch.manual_seed(SEED + epoch)
        m.train()
        for x, l, y, _ in train.batches(epoch):
            # Effacer les gradients du lot précédent.
            opt.zero_grad(set_to_none=True)
            # Comparer les logits aux indices UPOS des positions réelles.
            loss = F.cross_entropy(
                m(x, l).flatten(0, 1), y.flatten(), ignore_index=-100
            )
            # Calculer les gradients de la tête de classification.
            loss.backward()
            # Limiter la norme des gradients avant la mise à jour.
            nn.utils.clip_grad_norm_(m.parameters(), 1.0, error_if_nonfinite=True)
            # AdamW ajuste les paramètres de la tête.
            opt.step()
        # Sélectionner la meilleure époque sur la validation, sans consulter le test.
        hits = int((predict(m, dev).argmax(1) == dev.y).sum())
        history.append(hits)
        if hits > best:
            best = hits
            weights = {k: v.detach().clone() for k, v in m.state_dict().items()}
        print(
            kind,
            epoch,
            "/",
            EPOCHS,
            "Dev accuracy",
            round(100 * hits / len(dev.x), 3),
            flush=True,
        )
        tmp = path.with_suffix(".tmp")
        torch.save(
            dict(
                history=history,
                best=best,
                weights=weights,
                current=m.state_dict(),
                optimizer=opt.state_dict(),
            ),
            tmp,
        )
        # Remplacer le point de reprise seulement après écriture complète.
        tmp.replace(path)
    m.load_state_dict(weights)
    return m.eval(), dict(
        epoch=history.index(best) + 1, correct=history, tokens=len(dev.x)
    )


def adapt(base, tr, extra, count):
    torch.manual_seed(240)
    # Adapter une copie pour conserver le modèle de base.
    m = copy.deepcopy(base).train()
    opt = torch.optim.AdamW(m.parameters(), lr=0.00025)
    batches = iter((extra if extra is not None else tr).batches(24))

    def step(batch):
        x, l, y, _ = batch
        # Effacer les gradients du lot précédent.
        opt.zero_grad(set_to_none=True)
        # Comparer les logits aux indices UPOS des positions réelles.
        loss = F.cross_entropy(m(x, l).flatten(0, 1), y.flatten(), ignore_index=-100)
        # Calculer les gradients de la tête de classification.
        loss.backward()
        # Limiter la norme des gradients avant la mise à jour.
        nn.utils.clip_grad_norm_(m.parameters(), 1.0, error_if_nonfinite=True)
        # AdamW ajuste les paramètres de la tête.
        opt.step()

    for i, batch in enumerate(tr.batches(1)):
        step(batch)
        # Intercaler un lot supplémentaire tous les quatre lots du corpus principal.
        if i % 4 == 0 and i < 4 * count:
            step(next(batches))
    return m.eval()
