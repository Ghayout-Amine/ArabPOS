"""Filter morphological proposals using only words, predicted tags and train counts."""

from alkhalil import correct


def parse(s):
    return [tuple(t.rsplit("/", 1)) for t in s.split()]


from noms import LOC, PERSON

MODAL = {
    "لم",
    "لن",
    "قد",
    "سوف",
    "كي",
    "حتى",
    "أن",
    "لا",
    "لما",
    "هل",
    "إذا",
    "الذي",
    "التي",
    "الذين",
}
TITLES = (
    PERSON
    | LOC
    | {
        "السفير",
        "الرئيس",
        "السيدة",
        "الدكتور",
        "جامعة",
        "شركة",
        "مؤسسة",
        "فريق",
        "نادي",
        "وكالة",
        "رئيس",
        "مطار",
        "السيد",
        "مدينة",
    }
)


# Une chaîne vide autorise la proposition. Sinon, la chaîne précise le motif du refus.
def guard(i, word, why, raw, tags, words, ctx):
    prev = words[i - 1] if i else ""
    left = tags[i - 1] if i else ""
    right = tags[i + 1] if i + 1 < len(tags) else ""
    hist = ctx.freq.get(word, {})
    if why in ("verbe_seul", "verbe_pronom"):
        if raw[i] == "VERB":
            return ""
        if len(word) < 3 or word.startswith("ال"):
            return "forme_peu_probable"
        if prev in TITLES or left == "ADP":
            return "contexte_nominal"
        if prev in MODAL or hist.get("VERB", 0) >= 2:
            return ""
        if ctx.known(word) or left in ("X", "PROPN") or right in ("X", "PROPN"):
            return "nom_possible"
        if word.endswith("نا") and why == "verbe_pronom" and not hist.get("VERB", 0):
            return "suffixe_ambigu"
        if why == "verbe_seul" and left == "VERB":
            return "apres_verbe"
        if i == 0 or left in ("PUNCT", "CCONJ", "SCONJ", "PART"):
            return ""
        if right == "ADP" and word.startswith(("أ", "ي", "ت", "ن")):
            return ""
        return "verbe_non_confirme"
    if (
        why == "nom_propre_contexte"
        and hist.get("NOUN", 0) >= 3
        and not hist.get("PROPN", 0)
        and prev not in TITLES
        and raw[i] == "NOUN"
    ):
        return "nom_commun_frequent"
    return ""


# Comparer les propositions morphologiques au contexte avant leur intégration.
def compare(words, raw, tags, a, ctx):
    s3, log = correct(words, raw, tags, a)
    decisions = {row[0] - 1: row for row in log}
    out = []
    audit = []
    rebuild = []
    for i, w in enumerate(words):
        orig = [(w, tags[i])]
        if i not in decisions:
            rebuild.extend(orig)
            out.extend(orig)
            continue
        pos, _, b, t, fmt, why, cats = decisions[i]
        proposal = parse(fmt)
        rebuild.extend(proposal)
        reason = guard(i, w, why, raw, tags, words, ctx)
        use = orig if reason else proposal
        out.extend(use)
        audit.append((pos, w, b, t, fmt, why, reason or "accepte"))
    if rebuild != s3:
        raise ValueError("Alignement AlKhalil")
    return s3, out, audit
