import os

import torch
from transformers import AutoConfig, AutoModel, AutoTokenizer

torch.set_num_threads(min(os.cpu_count() or 2, 8))


class Encoder:
    def __init__(self):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        path = os.getenv("QWEN", "Qwen/Qwen2.5-0.5B")
        opts = (
            {}
            if os.path.isdir(path)
            else dict(revision="060db6499f32faf8b98477b0a26969ef7d8b9987")
        )
        self.tok = AutoTokenizer.from_pretrained(path, **opts)
        fast_cpu = (
            self.device == "cpu"
            and getattr(torch.cpu, "_is_avx512_bf16_supported", lambda: False)()
        )
        dtype = (
            torch.bfloat16
            if fast_cpu
            else (torch.float16 if self.device == "cuda" else torch.float32)
        )
        self.dtype = dtype
        cfg = AutoConfig.from_pretrained(path, **opts)
        cfg.num_hidden_layers = 16
        self.net = (
            AutoModel.from_pretrained(path, config=cfg, torch_dtype=dtype, **opts)
            .to(self.device)
            .eval()
        )

    @torch.no_grad()
    def features(self, sentences):
        # One representation per syntactic word, at its final subtoken.
        seq = []
        for k, words in enumerate(sentences):
            ids = []
            ends = []
            for i, w in enumerate(words):
                ids.extend(
                    self.tok.encode((" " if i else "") + w, add_special_tokens=False)
                )
                # Repérer le dernier sous-token de chaque mot dans la séquence causale.
                ends.append(len(ids) - 1)
            seq.append((len(ids), k, ids, ends))
        # Regrouper les longueurs proches afin de réduire le remplissage.
        seq.sort()
        rows = [None] * len(seq)
        while seq:
            block = [
                seq.pop()
                for _ in range(min(len(seq), max(1, min(40, 1700 // seq[-1][0]))))
            ]
            x = torch.zeros(
                (len(block), block[0][0]), dtype=torch.long, device=self.device
            )
            for i, (_, k, ids, ends) in enumerate(block):
                x[i, : len(ids)] = torch.tensor(ids, device=self.device)
            # Right padding is invisible to earlier states in a causal model.
            h = self.net(
                x, use_cache=False, output_hidden_states=False
            ).last_hidden_state
            for i, (_, k, ids, ends) in enumerate(block):
                # Normaliser chaque représentation puis rétablir l’ordre des phrases.
                rows[k] = torch.nn.functional.normalize(
                    h[i, ends].float(), dim=-1
                ).cpu()
        return torch.cat(rows)
