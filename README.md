# ArabPOS — Étiquetage morphosyntaxique (POS Tagging) de l'arabe par LLM et filtrage hybride

Projet universitaire réalisé dans le cadre du module **TALN** (Traitement Automatique du Langage Naturel) — **Master M2I**, **Faculté des Sciences d'Oujda**, **Université Mohammed Premier** (année universitaire **2026-2027**).

---

## 1. Présentation du projet

**ArabPOS** est un système d'étiquetage morphosyntaxique (*Part-of-Speech Tagging*) pour l'arabe standard moderne utilisant les 17 étiquettes universelles **UPOS** (*Universal Dependencies*). Il associe des représentations contextuelles issues de modèles de langage préentraînés (**CAMeLBERT-MSA** et **Qwen2.5-0.5B**) à des têtes de classification neuronales légères (**MLP** et **BiLSTM**), suivies d'une **couche de filtrage hybride** combinant décodage de Viterbi, contexte lexical, analyse morphologique **AlKhalil Morpho Sys 2** et règles linguistiques.

L'application inclut une interface web locale permettant de comparer en temps réel les prédictions brutes et les interventions successives des différentes étapes de filtrage.

---

## 2. Problématique et objectifs

L'étiquetage morphosyntaxique de l'arabe présente plusieurs défis majeurs :
- **Absence de voyellation** : une même forme graphique (par exemple `كتب`) peut correspondre à un verbe (*il a écrit*) ou à un nom (*des livres*).
- **Agglutination et segmentation** : les proclitiques et enclitiques (prépositions, conjonctions, pronoms suffixés) nécessitent une segmentation en mots syntaxiques alignée avec le standard Universal Dependencies.
- **Noms propres et entités hors vocabulaire** : les noms de personnes et de lieux sont fréquemment confondus avec des noms communs ou des adjectifs.

Les objectifs du projet sont :
1. Comparer un encodeur bidirectionnel spécialisé pour l'arabe (**CAMeLBERT-MSA**) et un LLM causal multilingue (**Qwen2.5-0.5B**) comme extracteurs de caractéristiques gelés.
2. Évaluer deux architectures de têtes de classification légères (**MLP** et **BiLSTM**).
3. Concevoir une couche de filtrage interprétable (Viterbi, contexte, morphologie AlKhalil et règles) capable d'améliorer la cohérence séquentielle et la généralisation sur des corpus externes (**UD Arabic PUD**).

---

## 3. Architecture générale

Le pipeline complet est orchestré par la fonction `analyze` dans `src/pipeline.py` :

```mermaid
flowchart TD
    A["Phrase arabe brute"] --> B["Segmentation en mots syntaxiques (src/segmentation.py)"]
    B --> C{"Encodeur gelé"}
    C -->|CAMeLBERT-MSA| D["Représentations contextuelles (768 -> 896 dim)"]
    C -->|Qwen2.5-0.5B, 16 couches| D
    D --> E["Têtes de classification : MLP et BiLSTM (src/tagger.py)"]
    E --> F["1. Prédiction brute (argmax)"]
    F --> G["2. Décodage de Viterbi (src/viterbi.py)"]
    G --> H["3. Filtrage contextuel et lexical (src/filtrage.py)"]
    H --> I["4. Analyse morphologique AlKhalil + règles (src/alkhalil.py, src/prudence.py, src/regles.py)"]
    I --> J["Étiquettes UPOS finales et journal des interventions"]
```

---

## 4. Encodeurs : Qwen2.5-0.5B et CAMeLBERT-MSA

Les deux encodeurs sont utilisés en mode gelé (sans réentraînement de leurs poids) et renvoient un vecteur par segment dans l'ordre du texte :

- **CAMeLBERT-MSA** (`CAMeL-Lab/bert-base-arabic-camelbert-msa`, `src/camelbert.py`) :
  Encodeur BERT bidirectionnel préentraîné sur l'arabe standard moderne (768 dimensions, complétées à 896 dans `Head.forward`). Les fichiers (`config.json`, `vocab.txt`, `pytorch_model.bin`, ~439 Mo) sont téléchargés automatiquement dans `modeles/camelbert/` avec vérification d'empreinte SHA-256.
- **Qwen2.5-0.5B** (`Qwen/Qwen2.5-0.5B`, `src/qwen.py`) :
  Modèle de langage causal de 0,5 milliard de paramètres dont seules les **16 premières couches** (`cfg.num_hidden_layers = 16`) sont chargées. La représentation de chaque mot syntaxique est extraite au niveau de son dernier sous-token puis normalisée (norme L2). Le modèle est téléchargé automatiquement au premier choix de cet encodeur (ou lu depuis la variable d'environnement `QWEN`).

---

## 5. Classification : MLP et BiLSTM

Définies dans `src/tagger.py` (`Head`), les deux têtes partagent une couche de projection commune :
1. Normalisation (`LayerNorm`) et complétion à 896 dimensions.
2. Projection linéaire `896 -> 128`, activation `GELU` et `Dropout(0.15)`.

Elles diffèrent ensuite par le traitement séquentiel :
- **MLP** : passe directement de la représentation projetée (128 dimensions) au classifieur linéaire vers les 17 étiquettes UPOS.
- **BiLSTM** : applique un `LSTM` bidirectionnel (`128 -> 64` par direction, soit 128 dimensions concaténées) sur les séquences compactées (`pack_padded_sequence`) avant le classifieur linéaire vers les 17 étiquettes UPOS.

Les quatre fichiers `.pt` entraînés (`CAMeLBERT_MLP.pt`, `CAMeLBERT_BiLSTM.pt`, `Qwen_MLP.pt`, `Qwen_BiLSTM.pt`) sont livrés dans `modeles/` et leur intégrité est vérifiée au démarrage via leur empreinte SHA-256 dans `modeles/parametres.json`.

---

## 6. Couche de filtrage

La méthode `Filtrage.appliquer` (`src/filtrage.py`) applique quatre étapes successives dont l'interface web affiche chaque intervention :

1. **Brut (`argmax`)** : étiquette la plus probable issue des logits du classifieur.
2. **Viterbi** : décodage séquentiel global (voir section 7).
3. **Filtre contextuel** : applique des indices lexicaux (`modeles/enrichi.npz`, `src/lexique.py`) et une base de noms de lieux (`modeles/lieux.json`, `src/lieux.py`), tout en protégeant les prédictions neuronales très confiantes (noms propres selon le seuil calibré dans `modeles/parametres.json`, adjectifs reconnus par brut et Viterbi, ou noms/verbes avec confiance >= 0,95 ou 0,98).
4. **Filtre hybride (AlKhalil + règles)** : confronte les étiquettes à l'analyseur morphologique AlKhalil (`src/prudence.py`) et applique des règles ciblées (`src/regles.py`) sur les interrogatifs, relatifs et pronoms. Cette étape peut réviser la segmentation (par exemple en détachant un pronom suffixé).

---

## 7. Décodage de Viterbi

Implémenté dans `src/viterbi.py` (`Fusion`), le décodage de Viterbi recherche la séquence d'étiquettes maximisant un score log-linéaire combinant :
- Les log-probabilités du réseau neuronal (`q`), mises à l'échelle par le facteur `scale` propre à chaque couple encodeur/tête (`0.65` pour MLP, `1.0` pour BiLSTM).
- Les scores lexicaux (`x`) issus des fréquences observées dans `modeles/hmm.json` (avec lissage `+ 0.5`).
- Des bonus locaux (`r`) pour la ponctuation (`PUNCT`), les nombres (`NUM`) et les mots suivant `لم` ou `لن` (`VERB` / `AUX`).
- Les log-probabilités de transition de début, internes et de fin de phrase lissées (`+ 0.5`).

Les poids configurés dans `modeles/filtre.json` sont `[1.0, 1.0, 0.25]` (lexique, règles locales, transitions).

---

## 8. Analyse morphologique AlKhalil

L'intégration avec **AlKhalil Morpho Sys 2** (équipe NLP Oujda) repose sur :
- `src/alkhalil.py` : télécharge automatiquement `modeles/AlkhalilMorphSys2.jar` (~61 Mo) si absent et vérifie son empreinte SHA-256, localise un JDK 17+ installé sur la machine et maintient un sous-processus Java persistant avec mémorisation des mots déjà analysés.
- `src/Bridge.java` : passerelle Java légère lisant les mots arabes sur l'entrée standard et renvoyant les analyses morphologiques (`stem`, `pos`, `type`, `proclitic`, `enclitic`) au processus Python.

---

## 9. Datasets PADT et PUD

Les jeux de données au format CoNLL-U se trouvent dans `data/` :
- **UD Arabic PADT** (`data/train.conllu`, `data/dev.conllu`, `data/test.conllu`) :
  - `train` : **6 075** phrases d'apprentissage.
  - `dev` : **905** phrases de développement après exclusion des recouvrements avec l'apprentissage.
  - `test` : **680** phrases de test (et sous-ensemble `hors_train` de **664** phrases écartant 16 phrases PADT recouvrant l'entraînement).
- **Adaptation** (`data/ajouts.tsv`) : **751** exemples complémentaires du projet.
- **UD Arabic PUD** (`data/pud/test.conllu`) : **1 000** phrases externes (Parallel Universal Dependencies) pour évaluer la généralisation hors domaine.
- **Diagnostic** (`nouvelle40`) : **40** phrases utilisées pour concevoir les règles de la couche hybride.

Les licences et notices officielles des corpus figurent dans `data/LICENSE.txt`, `data/README.md`, `data/pud/LICENSE.txt` et `data/pud/README.md`.

---

## 10. Structure du projet

```text
ArabPOS/
├── data/
│   ├── pud/
│   │   ├── LICENSE.txt
│   │   ├── README.md
│   │   └── test.conllu
│   ├── ajouts.tsv
│   ├── dev.conllu
│   ├── LICENSE.txt
│   ├── README.md
│   ├── SHA256SUMS
│   ├── test.conllu
│   └── train.conllu
├── modeles/
│   ├── CAMeLBERT_BiLSTM.pt
│   ├── CAMeLBERT_MLP.pt
│   ├── Qwen_BiLSTM.pt
│   ├── Qwen_MLP.pt
│   ├── enrichi.npz
│   ├── filtre.json
│   ├── hmm.json
│   ├── lieux.json
│   ├── names.json
│   ├── parametres.json
│   └── segmentation.json
├── src/
│   ├── alkhalil.py
│   ├── app.py
│   ├── Bridge.java
│   ├── camelbert.py
│   ├── contexte.py
│   ├── corpus.py
│   ├── entrainer.py
│   ├── evaluer.py
│   ├── filtrage.py
│   ├── formes.py
│   ├── lexique.py
│   ├── lieux.py
│   ├── metriques.py
│   ├── noms.py
│   ├── pipeline.py
│   ├── prudence.py
│   ├── qwen.py
│   ├── regles.py
│   ├── segmentation.py
│   ├── segmenter.py
│   ├── tagger.py
│   └── viterbi.py
├── web/
│   ├── app.js
│   ├── data.js
│   ├── index.html
│   └── style.css
├── .gitignore
├── evaluation.csv
├── LANCER.cmd
├── README.md
└── requirements.txt
```

> Les répertoires volumineux téléchargés automatiquement (`modeles/camelbert/`, `modeles/AlkhalilMorphSys2.jar`, caches Hugging Face) ainsi que `.venv/` et `entrainement/` sont exclus du suivi Git via `.gitignore`.

---

## 11. Prérequis

- **Python 3.11**
- **JDK 17 ou 21** avec `java` disponible dans le `PATH` (ou via `JAVA_HOME` / `JDK_HOME`, ou installé dans les emplacements standards Windows)
- Dépendances Python (`requirements.txt`) :
  - `numpy>=1.26,<3`
  - `torch==2.7.1`
  - `transformers==4.51.3`
  - `tokenizers==0.21.4`

---

## 12. Installation et lancement sous Windows

### Lancement automatique (`LANCER.cmd`)

Extraire le dossier complet avant de démarrer. Sous Windows, lancer `LANCER.cmd`.

Au premier lancement, le script :
1. Crée un environnement Python 3.11 isolé dans `.venv\`.
2. Installe les dépendances depuis `requirements.txt`.
3. Démarre le serveur local (`python -B -u src\app.py`) et ouvre l'interface web dans le navigateur par défaut.

Le téléchargement des dépendances, de **CAMeLBERT** (439 Mo) et du JAR **AlKhalil** (61 Mo) nécessite une connexion Internet au premier démarrage. **Qwen** est téléchargé séparément au premier choix de cet encodeur. Garder la console ouverte et arrêter avec `Ctrl+C`. Les phrases sont analysées localement.

### Installation manuelle

Pour une installation manuelle dans un environnement Python 3.11 depuis ce dossier, exécuter les deux commandes suivantes :

```bash
python -m pip install -r requirements.txt
python src/app.py
```

### Vérification rapide en ligne de commande

Pour vérifier le chargement du moteur, des poids, de la passerelle AlKhalil et exécuter le test de démarrage sans ouvrir le serveur HTTP :

```bash
python src/app.py --test
```

### Configuration hors ligne / variables d'environnement

En cas de connexion limitée :
- Placer les fichiers de CAMeLBERT (`config.json`, `vocab.txt`, `pytorch_model.bin`) dans `modeles/camelbert/` (ou définir `ARABPOS_BERT`).
- Placer `AlkhalilMorphSys2.jar` dans `modeles/` (ou définir `ARABPOS_JAR`). Les empreintes des fichiers sont vérifiées automatiquement.
- La variable d'environnement `QWEN` peut pointer vers une copie locale de `Qwen2.5-0.5B`.

### Apprentissage et évaluation (facultatif)

Les quatre têtes entraînées sont livrées avec les paramètres de décodage. Les commandes facultatives suivantes utilisent l'environnement installé (remplacer `CAMeLBERT` par `Qwen` pour le second encodeur) :

```bash
python src/entrainer.py CAMeLBERT
python src/evaluer.py test CAMeLBERT
python src/evaluer.py pud CAMeLBERT
```

L'entraînement des têtes et leur adaptation produisent des poids séparés dans `entrainement/`. Les ressources lexicales et les paramètres de filtrage restent fixes. Les nouvelles têtes doivent être recalibrées avant un éventuel remplacement. L'évaluation utilise les poids fournis et traite une phrase à la fois ; les résultats peuvent varier légèrement selon le regroupement en lots et la précision numérique.

---

## 13. Exemple d'analyse d'une phrase arabe

Dans l'interface web, il est possible de comparer le rôle du contexte et des trois réglages de filtrage sur des phrases ambiguës :

- Phrase 1 : `كتب محمد الدرس.` (*Mohammed a écrit la leçon.*) → `كتب` est analysé comme un verbe (`VERB`).
- Phrase 2 : `هذه كتب مفيدة.` (*Ce sont des livres utiles.*) → `كتب` est désambiguïsé comme un nom (`NOUN`).

L'interface affiche successivement les sorties `brut`, `viterbi`, `contexte`, `morphologie` et `hybride`, ainsi que le journal détaillé des interventions.

---

## 14. Résultats expérimentaux

Les résultats ci-dessous proviennent directement de `evaluation.csv` (micro-F1 en `%` sur l'alignement des segments et étiquettes, ponctuation incluse, et nombre de phrases exactes `exact_*`).

### Corpus PADT — `test` (`n = 680`)

| Encodeur | Tête | Brut (%) | Viterbi (%) | Hybride (%) | Exact Brut | Exact Viterbi | Exact Hybride |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CAMeLBERT | MLP | 94.4277 | 94.9964 | 92.8647 | 219 | 251 | 150 |
| CAMeLBERT | BiLSTM | 94.5372 | 95.0635 | 93.0625 | 219 | 251 | 154 |
| Qwen | MLP | 94.0320 | 94.7315 | 92.6000 | 182 | 240 | 138 |
| Qwen | BiLSTM | 94.4453 | 94.8127 | 92.8030 | 217 | 248 | 148 |

### Corpus PADT — `hors_train` (`n = 664`, sans les 16 phrases recouvrant l'entraînement)

| Encodeur | Tête | Brut (%) | Viterbi (%) | Hybride (%) | Exact Brut | Exact Viterbi | Exact Hybride |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CAMeLBERT | MLP | 94.4216 | 94.9954 | 92.9182 | 205 | 238 | 148 |
| CAMeLBERT | BiLSTM | 94.5314 | 95.0627 | 93.1095 | 205 | 238 | 151 |
| Qwen | MLP | 94.0462 | 94.7333 | 92.6564 | 173 | 227 | 136 |
| Qwen | BiLSTM | 94.4464 | 94.8148 | 92.8564 | 204 | 235 | 145 |

### Corpus externe UD Arabic PUD — `pud` (`n = 1 000`)

| Encodeur | Tête | Brut (%) | Viterbi (%) | Hybride (%) | Exact Brut | Exact Viterbi | Exact Hybride |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CAMeLBERT | MLP | 78.2175 | 78.5499 | 81.2940 | 47 | 44 | 59 |
| CAMeLBERT | BiLSTM | 78.2512 | 78.5355 | 81.2651 | 44 | 43 | 58 |
| Qwen | MLP | 76.4013 | 78.3524 | 81.1253 | 31 | 44 | 58 |
| Qwen | BiLSTM | 77.1384 | 78.2753 | 80.9953 | 36 | 37 | 49 |

### Jeu diagnostique — `nouvelle40` (`n = 40`)

| Encodeur | Tête | Brut (%) | Viterbi (%) | Hybride (%) | Exact Brut | Exact Viterbi | Exact Hybride |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CAMeLBERT | MLP | 87.7944 | 87.7944 | 97.6744 | 19 | 19 | 35 |
| CAMeLBERT | BiLSTM | 88.2227 | 87.7944 | 98.5201 | 19 | 19 | 37 |
| Qwen | MLP | 80.9422 | 86.5096 | 95.5603 | 7 | 15 | 30 |
| Qwen | BiLSTM | 84.3683 | 86.5096 | 95.3390 | 13 | 15 | 30 |

---

## 15. Limites et perspectives

- **Écart de conventions entre corpus** : le filtre hybride améliore nettement le F1 sur le corpus externe **PUD** (+2,7 à +4,7 points selon l'architecture), mais réduit celui sur **PADT**, notamment en raison des conventions d'annotation des relatifs.
- **Effets de bord des règles** : une règle locale ou morphologique peut introduire une erreur sur des constructions atypiques ; les 40 phrases du diagnostic ont servi à concevoir ces règles et les corpus ont été consultés au cours du développement, de sorte que ces résultats descriptifs ne garantissent pas la performance en saisie libre.
- **Perspectives** : affiner l'alignement des conventions de segmentation et d'annotation des relatifs entre PADT et PUD, et explorer le réglage fin partiel (LoRA) des couches supérieures des encodeurs.

---

## 16. Auteurs et encadrant

- **Réalisé par** :
  - **Amine GHAYOUT**
  - **Bilal AMRANI-ZERIFI**
- **Encadré par** : **Pr Azzeddine Mazroui**
- **Établissement** : Université Mohammed Premier — Faculté des Sciences d'Oujda (Master M2I, Module TALN, 2026-2027)

---

## 17. Références et licences

- **UD Arabic PADT** : <https://github.com/UniversalDependencies/UD_Arabic-PADT> — Licence **CC BY-NC-SA 3.0** (`data/LICENSE.txt`)
- **UD Arabic PUD** : <https://github.com/UniversalDependencies/UD_Arabic-PUD> — Licence **CC BY-SA 3.0** (`data/pud/LICENSE.txt`)
- **Qwen2.5-0.5B** : <https://huggingface.co/Qwen/Qwen2.5-0.5B>
- **CAMeLBERT-MSA** : <https://huggingface.co/CAMeL-Lab/bert-base-arabic-camelbert-msa>
- **AlKhalil Morpho Sys 2** : équipe NLP Oujda — L'adresse de téléchargement et le contrôle d'intégrité SHA-256 figurent dans `src/alkhalil.py`.
