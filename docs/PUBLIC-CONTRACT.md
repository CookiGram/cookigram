# Validation publique du contrat `.gram`

## Contrat utilisé par la CI

La CI installe le paquet public [`cookigram-contract`](https://github.com/PierreCsn/cookigram-contract)
directement depuis GitHub, à la référence immuable `v1.2.0`, lue dans
`.builder.json` (`contract_version`, `contract_source_sha`) : la CI valide le
corpus avec la version embarquée par le builder.

```text
CONTRACT_VERSION=1.2.0
CONTRACT_REF=v1.2.0
CONTRACT_SHA=bf7e88cf9347df94cea114ec7c7111f100849b47
CLI=python -m cookigram_contract validate .
```

Le job interroge les références directe et peeled du tag `v1.2.0` : il préfère
le commit peeled d'un tag annoté, et utilise la référence directe du tag léger
publié pour 1.2.0. Il vérifie qu'elle résout vers
`bf7e88cf9347df94cea114ec7c7111f100849b47`, puis installe cette référence et
valide le corpus complet, y compris `recipes/`, `.gram/ingredients.yaml` et
`.gram/ingredient-provenance.yaml`. Le parser et le schéma ne sont pas copiés
dans ce dépôt.

## Chemins de validation

| Contexte | Validation | Secret privé |
| --- | --- | --- |
| PR, y compris depuis un fork | `recipe-check` valide avec Contract v1.2.0; `qualified-pages-pr-check` construit avec le builder public vérifié | Non |
| Push `main` / dispatch | `recipe-check` valide avec Contract v1.2.0; `qualified-pages-artifact` construit et publie l'artefact qualifié | Non |

La CI du catalogue ne dépend pas du dépôt privé Core ni d'un secret Core.
L'audit des illustrations reste public et bloquant pour toutes les PR.

## Pipeline qualifié (Contract 1.2.0)

Les jobs `qualified-pages-pr-check` et `qualified-pages-artifact` construisent
le site avec le même builder public pinné par `.builder.json`, sous
`CONTRACT_VERSION=1.2.0`; seul le job de push publie l'artefact.

`.builder.json` contient 8 clés : `release`, `artifact`, `sha256`, `core_sha`,
`contract_version`, `contract_source_sha`, `contract_artifact`,
`contract_sha256`. Le contrat embarqué est la version `1.2.0` à
`contract_source_sha=bf7e88cf9347df94cea114ec7c7111f100849b47`.

Le job écrit `_site/provenance.json` avec `contract_source_sha` (nommage
canonique, D1) et les autres pins. `pages.yml` vérifie `provenance.json`
avant déploiement, sans rebuild.

`recipe-check` est passé à Contract 1.1.0 dans #659, puis les pins et le
builder ont été coordonnés en 1.2.0 par Contract #6, Core #454 et Catalogue
#671. L'historique et les SHA qualifiés figurent dans
[`CATALOGUE-CONTRACT-CORE.md`](CATALOGUE-CONTRACT-CORE.md).

## Contrôle déterministe des pins

[`scripts/check-pins.py`](../scripts/check-pins.py) vérifie les références
utilisées par les workflows, sans recopier le parseur `.gram` :

```bash
python scripts/check-pins.py --json
python scripts/check-pins.py --markdown --no-remote
```

Le code de sortie `0` signifie que les pins contrôlables sont cohérents ; `1`
signale une incohérence ou une référence introuvable ; `2` signale une erreur
d'utilisation ou d'exécution. Le rapport JSON contient les valeurs et les
codes de contrôle, et le rapport Markdown est lisible dans les logs ou par un
agent.

`CONTENT_SHA` est comparé au commit checkouté. `CONTRACT_VERSION` et
`CONTRACT_SHA` sont lus dans le job public de CI, puis le tag public est résolu
avec `git ls-remote` sur les deux références exactes du tag. `.core-version` est
comparé à `core_sha` dans `.builder.json`. Les deux jobs qualifiés vérifient
la version et le SHA Contract, la release et l'artefact du builder, son
SHA256, le manifeste interne du bundle et la provenance Pages. Cette
qualification n'utilise aucun checkout privé Core.

## Frontière Catalogue / Contract / Core

La séparation des responsabilités entre le catalogue, le contrat et le moteur
— cartographie CI, écarts et chemin self-hosting tiers — est décrite dans
[`CATALOGUE-CONTRACT-CORE.md`](CATALOGUE-CONTRACT-CORE.md)
(référence [`cookigram-core#318`](https://github.com/CookiGram/cookigram-core/issues/318)).
