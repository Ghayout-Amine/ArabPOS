import hashlib
import os
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
URL = "https://www.demo.oujda-nlp-team.net/traitement/AlkhalilMorphSys2.jar"
HASH = "be6e0192c5e607339615123f8088887dc41549a90739e2f22416cd0df515a504"


# Localiser la bibliothèque morphologique utilisée par la passerelle Java.
def jarfile():
    path = Path(
        os.environ.get("ARABPOS_JAR", BASE.parent / "modeles/AlkhalilMorphSys2.jar")
    )
    if not path.exists():
        print("Telechargement officiel AlKhalil (61 Mo)", flush=True)
        tmp = path.with_suffix(".part")
        try:
            with urllib.request.urlopen(URL, timeout=90) as src, tmp.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            if hashlib.sha256(tmp.read_bytes()).hexdigest() != HASH:
                raise RuntimeError("Version JAR differente")
            tmp.replace(path)
        except Exception:
            print("Source :", URL, "\nEmplacement attendu :", path)
            raise
    if hashlib.sha256(path.read_bytes()).hexdigest() != HASH:
        raise RuntimeError("Empreinte du JAR incompatible")
    return path


def java():
    paths = [shutil.which("java")]
    for k in ("JAVA_HOME", "JDK_HOME"):
        if os.getenv(k):
            paths.insert(0, Path(os.environ[k]) / "bin/java.exe")
    for folder in [
        "Java",
        "Eclipse Adoptium",
        "Microsoft",
        "Amazon Corretto",
        "BellSoft",
    ]:
        paths += list(
            (Path(os.getenv("ProgramFiles", "C:/Program Files")) / folder).glob(
                "*/bin/java.exe"
            )
        )
    for p in paths:
        if not p:
            continue
        try:
            r = subprocess.run(
                [str(p), "--list-modules"], capture_output=True, timeout=15
            )
            match = re.search(rb"jdk.compiler@(\d+)", r.stdout)
            if match and int(match[1]) >= 17:
                return str(p)
        except (OSError, subprocess.TimeoutExpired):
            pass
    raise RuntimeError(
        "JDK 17+ requis. Installer un JDK 17 ou 21 puis rouvrir le lanceur. Voir README.md."
    )


def clean(s):
    return re.sub("[ـً-ٰٟ#]", "", s)


class Analyzer:
    # Préparer le processus qui reçoit les formes arabes sur son entrée standard.
    def __enter__(self):
        self.memo = {}
        self.proc = subprocess.Popen(
            [
                java(),
                "-Xmx1024m",
                "-Dfile.encoding=UTF-8",
                "-cp",
                str(jarfile()),
                str(BASE / "Bridge.java"),
            ],
            cwd=BASE,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf8",
        )
        if not self("كتب"):
            raise RuntimeError("Analyseur indisponible")
        return self

    # Libérer les ressources Java à la fermeture du contexte Python.
    def __exit__(self, *args):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.proc.stdout.close()

    # Réutiliser les analyses mémorisées pour éviter de renvoyer le même mot à Java.
    def __call__(self, w):
        if not re.fullmatch("[ء-ي]{2,32}", w):
            return ()
        if w not in self.memo:
            self.proc.stdin.write(w + "\n")
            self.proc.stdin.flush()
            rows = []
            for line in self.proc.stdout:
                if line.strip() == "END":
                    break
                if line.startswith("ROW\t"):
                    _, stem, pos, typ, pr, en = line.rstrip("\r\n").split("\t")
                    rows.append((clean(stem), pos, typ, clean(pr), clean(en)))
            else:
                raise RuntimeError("Arret du processus AlKhalil")
            self.memo[w] = tuple(dict.fromkeys(rows))
        return self.memo[w]


# Convertir les catégories reconnues en UPOS et signaler les cas indécis par ?.
def category(pos, typ):
    if pos == "فعل":
        return "VERB"
    if pos != "اسم":
        return "?"
    if typ == "اسم علم":
        return "PROPN"
    if "موصول" in typ:
        return "PRON"
    if typ in ("اسم جامد", "مصدر أصلي", "مصدر ميمي", "اسم مكان", "اسم زمان", "اسم آلة"):
        return "NOUN"
    return "?"


# Examiner les lectures possibles et journaliser les remplacements retenus.
def correct(words, raw, tags, analyze, split=True):
    out = []
    log = []
    for i, (w, b, t) in enumerate(zip(words, raw, tags, strict=True)):
        prev = tags[i - 1] if i else ""
        nxt = tags[i + 1] if i + 1 < len(words) else ""
        answer = [(w, t)]
        why = ""
        if t == "X" or (
            split and w.endswith(("كم", "هما", "هن", "نا", "ها", "هم")) and t == "VERB"
        ):
            rows = analyze(w)
            direct = [(s, p, k) for s, p, k, a, e in rows if not e and a in ("", "ال")]
            cats = {category(p, k) for s, p, k in direct}
            splits = {
                (s, e)
                for s, p, k, a, e in rows
                if p == "فعل"
                and not a
                and e in ("كم", "هما", "هن", "نا", "ها", "هم")
                and s + e == w
            }
            kin = {
                (s, e)
                for s, p, k, a, e in rows
                if p == "اسم"
                and not a
                and s in ("أب", "أخ", "أم")
                and e == "ي"
                and s + e == w
            }
            if (
                split
                and len(splits) == 1
                and all(p == "فعل" and e and not a for s, p, k, a, e in rows)
            ):
                s, e = next(iter(splits))
                answer = [(s, "VERB"), (e, "PRON")]
                why = "verbe_pronom"
            elif split and kin and prev in ("VERB", "ADP", "NOUN") and nxt != "PROPN":
                s, e = next(iter(kin))
                answer = [(s, "NOUN"), (e, "PRON")]
                why = "possessif_parenté"
            elif t == "X":
                tag = "X"
                if b == "ADJ" and any(p == "اسم" for _, p, _ in direct):
                    tag = "ADJ"
                    why = "adjectif_brut"
                elif cats == {"VERB"}:
                    tag = "VERB"
                    why = "verbe_seul"
                elif cats == {"NOUN"} and w.startswith("ال"):
                    tag = "NOUN"
                    why = "nom_defini"
                elif (
                    "PROPN" in cats
                    and not w.startswith("ال")
                    and (prev in ("VERB", "ADP") or nxt == "VERB")
                    and not (
                        prev == "VERB"
                        and nxt == "NOUN"
                        and words[i + 1].startswith("ال")
                        and b == "ADJ"
                    )
                ):
                    tag = "PROPN"
                    why = "nom_propre_contexte"
                answer = [(w, tag)]
            if why:
                log.append(
                    (
                        i + 1,
                        w,
                        b,
                        t,
                        " ".join(x + "/" + y for x, y in answer),
                        why,
                        ",".join(sorted(cats)),
                    )
                )
        out.extend(answer)
    return out, log
