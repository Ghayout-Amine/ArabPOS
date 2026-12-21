import hashlib
import time
import urllib.request

import numpy as np
import torch

REPO = "CAMeL-Lab/bert-base-arabic-camelbert-msa"
REV = "277069fd3645fedb22b746caf38d111aadee0241"
FILES = {
    "config.json": (
        468,
        "db65595aa025936628d4d4b5aae80ac88fd7607d3ddd28c516373f96c4ae56c2",
    ),
    "vocab.txt": (
        304561,
        "1df5f8da6ad6c56153c7a974c0b149bb7a0a6e332bcfa795c99deee6c1136ce2",
    ),
    "pytorch_model.bin": (
        438873130,
        "9722aea92b8d982e84b9234319d8e1da5ac690c7f1cb587d0f98322a06473196",
    ),
}


# Contrôler les ressources locales avant de les réutiliser.
def valid(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def download(folder):
    folder.mkdir(exist_ok=True, parents=True)
    for name, (size, digest) in FILES.items():
        path = folder / name
        if valid(path, size, digest):
            continue
        tmp = folder / (name + ".part")
        for revision in (REV, "main", REV):
            url = f"https://huggingface.co/{REPO}/resolve/{revision}/{name}"
            try:
                offset = tmp.stat().st_size if tmp.exists() else 0
                if offset >= size:
                    offset = 0
                req = urllib.request.Request(
                    url, headers={"Range": f"bytes={offset}-"} if offset else {}
                )
                print("Chargement", name, round(size / 1e6, 2), "Mo", flush=True)
                with urllib.request.urlopen(req, timeout=100) as stream:
                    append = (
                        offset
                        and stream.status == 206
                        and stream.headers.get("Content-Range", "").startswith(
                            "bytes " + str(offset) + "-"
                        )
                    )
                    with tmp.open("ab" if append else "wb") as out:
                        while block := stream.read(1024 * 1024):
                            out.write(block)
                            if out.tell() > size:
                                raise ValueError("Taille inattendue")
                            if out.tell() % (32 * 1024 * 1024) == 0:
                                print(round(out.tell() / size * 100), "%", flush=True)
                if not valid(tmp, size, digest):
                    raise ValueError("Empreinte ou taille incorrecte")
                tmp.replace(path)
                break
            except Exception as exc:
                print(type(exc).__name__, str(exc)[:130], flush=True)
                time.sleep(2)
        else:
            raise RuntimeError(
                "Placer "
                + name
                + " depuis "
                + url
                + " dans "
                + str(folder)
                + " et relancer."
            )


class Camel:
    def __init__(self, folder):
        from transformers import BertModel, BertTokenizerFast

        download(folder)
        self.tok = BertTokenizerFast(
            vocab_file=str(folder / "vocab.txt"),
            do_lower_case=False,
            strip_accents=False,
            model_max_length=512,
        )
        self.net = (
            BertModel.from_pretrained(
                str(folder),
                local_files_only=True,
                add_pooling_layer=False,
                weights_only=True,
            )
            .eval()
            .requires_grad_(False)
        )
        self.memo = {}

    @torch.inference_mode()
    def encode(self, seq):
        chunks = []
        total = 0
        for words in seq:
            ids = []
            ends = []
            for w in words:
                # Mémoriser la tokenisation du mot, jamais son vecteur qui dépend du contexte.
                if w not in self.memo:
                    self.memo[w] = self.tok.encode(w, add_special_tokens=False) or [
                        self.tok.unk_token_id
                    ]
                part = self.memo[w]
                if len(part) > 510:
                    raise ValueError("Mot trop long")
                # Réserver deux positions pour CLS et SEP et éviter de couper un mot.
                if len(ids) + len(part) > 510:
                    chunks.append((total - len(ends), ids, ends))
                    ids = []
                    ends = []
                ids.extend(part)
                # Le décalage dû à CLS place le dernier sous-token à cet indice.
                ends.append(len(ids))
                total += 1
            if ends:
                chunks.append((total - len(ends), ids, ends))
        out = np.empty((total, 768), dtype=np.float16)
        chunks.sort(key=lambda item: len(item[1]))
        while chunks:
            width = len(chunks[-1][1]) + 2
            batch = [chunks.pop() for _ in range(min(len(chunks), 24, 1200 // width))]
            ids = torch.full(
                (len(batch), width), self.tok.pad_token_id, dtype=torch.long
            )
            mask = torch.zeros_like(ids)
            for i, (_, tokens, _) in enumerate(batch):
                n = len(tokens) + 2
                ids[i, :n] = torch.tensor(
                    [self.tok.cls_token_id, *tokens, self.tok.sep_token_id]
                )
                # Activer uniquement les positions utiles, y compris les deux marqueurs.
                mask[i, :n] = 1
            h = self.net(input_ids=ids, attention_mask=mask).last_hidden_state
            for i, (start, _, ends) in enumerate(batch):
                # Extraire 768 valeurs par segment puis rétablir l’ordre du texte.
                out[start : start + len(ends)] = h[i, ends].numpy()
        return out
