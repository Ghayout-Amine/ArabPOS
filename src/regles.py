"""Fixed hypotheses. No evaluation data, corpus identifier or reference tag is passed here."""

Q = {"كيف", "أين", "متى"}
REL = set("الذي التي اللذان اللذين اللتان اللتين الذين اللاتي اللواتي اللائي".split())
KIN = {"أبي", "أخي", "أمي"}


# Produire des remplacements indexés pour conserver les positions avant découpage.
def propose(row, analyze):
    log = []
    for i, (w, t) in enumerate(row):
        before, left = row[i - 1] if i else ("", "")
        after, right = row[i + 1] if i + 1 < len(row) else ("", "")
        if (
            w in Q
            and t in ("DET", "X", "PRON")
            and (not i or left in ("PUNCT", "CCONJ"))
            and right in ("VERB", "AUX", "PART")
            and any(x in ("؟", "?") for x, y in row[i + 1 :])
        ):
            log.append((i, "questions", "interrogatif", [(w, "ADV")]))
        if (
            w in REL
            and t in ("DET", "X")
            and i
            and left in ("NOUN", "PROPN", "ADJ", "PRON")
            and right not in ("", "PUNCT")
            and any(k == "موصول" and not a and not e for s, p, k, a, e in analyze(w))
        ):
            log.append((i, "relatifs", "relatif", [(w, "PRON")]))
        if (
            w in KIN
            and t in ("NOUN", "PROPN", "X")
            and left in ("VERB", "ADP")
            and right not in ("PROPN", "X")
            and not after.startswith(("بن", "ابن"))
            and any(
                s == w[:-1] and p == "اسم" and not a and e == "ي"
                for s, p, k, a, e in analyze(w)
            )
        ):
            log.append((i, "pronoms", "possession", [(w[:-1], "NOUN"), ("ي", "PRON")]))
        if (
            t in ("VERB", "X")
            and len(w) >= 5
            and w.endswith(("كم", "ني", "هما", "هن"))
            and left not in ("ADP", "PROPN")
            and (t == "VERB" or not i or left in ("PUNCT", "PART", "CCONJ", "SCONJ"))
        ):
            readings = analyze(w)
            choices = {
                (s, e)
                for s, p, k, a, e in readings
                if p == "فعل"
                and not a
                and e in ("كم", "ني", "هما", "هن")
                and s + e == w
                and len(s) >= 3
            }
            if len(choices) == 1 and not any(
                not a and not e and p == "اسم" for s, p, k, a, e in readings
            ):
                s, e = next(iter(choices))
                log.append((i, "pronoms", "objet", [(s, "VERB"), (e, "PRON")]))
    return log
