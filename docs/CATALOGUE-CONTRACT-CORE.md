# Frontière Catalogue / Contract / Core

> Référence d'architecture pour
> [`cookigram-core#318`](https://github.com/CookiGram/cookigram-core/issues/318)
> — découpler catalogue, contrat et Core pour le self-hosting.
> Complète [`PUBLIC-CONTRACT.md`](PUBLIC-CONTRACT.md), qui décrit le chemin de
> validation publique en détail.

```text
cookigram-contract
        ↓
valide la conformité
        ↓
catalogue

cookigram-core
        ↓
consomme un catalogue conforme
        ↓
build/runtime

Core × catalogue
        ↓
compatibility workflow séparé
```

## Qui possède quoi

| Responsabilité | Propriétaire | Dépôt |
| --- | --- | --- |
| Définition de la validité d'un catalogue (structure, Gram, ingrédients, provenance, métadonnées, artefacts attendus) | `cookigram-contract` | [`CookiGram/cookigram-contract`](https://github.com/CookiGram/cookigram-contract) |
| Conformité du contenu officiel (recettes, `.gram/`, images, prompts, SEO éditorial) | CI catalogue, via Contract uniquement | ce dépôt (`CookiGram/cookigram`) |
| Moteur, générateur, parsing/modèle, UI/JS, fixtures contractuelles intentionnelles | CI Core | `CookiGram/cookigram-core` (privé) |
| Preuve qu'un Core donné construit le catalogue officiel | workflow de compatibilité séparé (hors CI normale) | `cookigram-core` (cible) |
| Qualification de l'artefact publié et sa provenance | chaîne `ci.yml` → `pages.yml` | ce dépôt |

Invariants :

* la validité d'un catalogue est définie **exclusivement** par Contract ;
* si un catalogue passe Contract mais casse Core, c'est un **bug Core ou une
  lacune du contrat**, pas une recette invalide ;
* le catalogue officiel est **un catalogue parmi d'autres** ;
* une PR Core ordinaire ne nécessite pas le corpus officiel (~199 recettes) ;
* un catalogue se déclare conforme **sans Core** ;
* la qualification Pages et sa provenance ne sont jamais affaiblies.

## Cartographie CI réelle (état vérifié 2026-12-06)

### `cookigram-contract`

| Job | Valide | Propriétaire | Dépend de Core | Dépend du catalogue officiel | Corpus | Déclenchement | Bloque les PR | Duplication |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `test` (`ci.yml`) | tests unitaires + `validate examples/minimal-content` | Contract | non | non | fixture | push `main` + PR | oui | non |

### `CookiGram/cookigram` (ce dépôt)

| Job | Valide | Propriétaire | Dépend de Core | Dépend du catalogue officiel | Corpus | Déclenchement | Bloque les PR | Duplication |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `recipe-check` (`ci.yml`) | pin Contract (`CONTRACT_VERSION`/`CONTRACT_SHA`), `cookigram_contract validate .`, images/prompts, lint SEO, planner JS, tests unitaires | Catalogue | non | soi-même | complet | PR + push `main` + dispatch | oui | non — c'est la validation de référence |
| `qualified-pages-artifact` (`ci.yml`) | build complet avec le **builder public pinné** (`.builder.json` + `.core-version`, SHA256 vérifié), `check-generated-surfaces`, `provenance.json`, upload `cookigram-pages-<sha>` | Publication | builder public pinné, sans secret | soi-même | complet | push `main` + dispatch | gate de qualification sur push | non — c'est la preuve de constructibilité |
| `qualified-pages-pr-check` (`ci.yml`) | même build qualifié et provenance, sans publication | Publication | builder public pinné, sans secret | soi-même | complet | PR, y compris forks | oui | non — qualification PR sans artefact publiable |
| `build` (`pages.yml`) | déploie **exactement** l'artefact qualifié (vérification `provenance.json`, pas de rebuild) | Publication | non (artefact déjà qualifié) | soi-même | artefact | `workflow_run` CI `main` verte + dispatch manuel | n/a | non |
| `sync` (`sync-core-pin.yml`) | converge `.core-version` + `.builder.json` vers le builder vérifié, rejoue la CI candidate puis `main`, puis Pages | Publication | release publique du builder | soi-même | complet (via CI rejouées) |toutes les 15 min + `repository_dispatch` + dispatch | n/a | amplification assumée (voir E5) |

### `CookiGram/cookigram-core` (privé)

| Job | Valide | Propriétaire | Dépend de Core | Dépend du catalogue officiel | Corpus | Déclenchement | Bloque les PR | Duplication |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `recipe-check` | `generator.recipe_check tests/fixtures/recipes` (7 fixtures) | Core | soi-même | non | fixtures | PR + push `main` + dispatch | oui | non — conforme à la cible |
| `fast-checks` | `pre_pr_check --fast` (lint, types, JS) | Core | soi-même | non | fixtures | PR + push `main` + dispatch | oui | non |
| `engine-tests` | `pytest` (couverture 80 %) + `generator.build` (contenu Core local) | Core | soi-même | non | local | PR + push `main` + dispatch | oui | non |
| `e2e` (Playwright) | PWA complète construite sur les fixtures Core (`tests/fixtures/recipes`) | Core | soi-même | non | fixtures | PR + push `main` + dispatch | oui | non — le catalogue officiel passe par compat-catalog |
| `publish` (`publish-builder.yml`) | exige la CI Core verte pour le SHA exact, publie le wheel immuable et le builder public qualifié `core-<sha7>` + `builder-provenance.json` vers les releases publiques, déclenche `core-builder-published` | Release Core | soi-même | non — E2E utilise les fixtures; compat-catalog teste le catalogue officiel séparément | n/a | CI `main` verte + dispatch | n/a | non |
| `compat` (`compat-catalog.yml`) | valide Contract, construit Core et exécute Playwright sur le catalogue officiel; résume les SHA Core, catalogue et Contract | Compatibilité | source Core testé | oui | officiel complet | hebdomadaire, après publication réussie du builder, ou dispatch manuel | n/a | preuve dédiée hors CI normale |

## Écarts classés (selon #318)

* **E1 — intégration privée retirée (#318).** Le job `private-integration` a
  été supprimé : la conformité du catalogue relève de Contract et la
  constructibilité est qualifiée par `qualified-pages-artifact` avec le
  builder public épinglé, dont les empreintes et le manifest sont vérifiés.
  La compatibilité source Core × catalogue reste au workflow dédié
  `compat-catalog.yml` de Core; aucune validation moteur privée redondante ne
  s'exécute dans la CI du catalogue.
* **E2 — gate éditorial distinct.** `--strict-atomic` reste appliqué aux
  recettes modifiées dans `qualified-pages-artifact` et
  `qualified-pages-pr-check`. C'est une exigence éditoriale supplémentaire du
  catalogue officiel, distincte de la conformité publique Contract; elle ne
  remplace ni n'assouplit aucun contrôle.
* **E3 — CI Core sur fixtures (acquis).** Le job `e2e` de Core ne checkout
  pas le catalogue officiel. Sans `CONTENT_DIR`,
  `playwright.config.js` passe `--recipes-dir tests/fixtures/recipes`; le
  workflow `compat-catalog.yml` réserve les parcours du catalogue officiel à
  la qualification dédiée.
* **E4 — compatibilité source × catalogue hors CI normale (acquis).** Le
  workflow Core [`compat-catalog.yml`](https://github.com/CookiGram/cookigram-core/blob/main/.github/workflows/compat-catalog.yml)
  existe et s'exécute chaque semaine, après une publication réussie du builder
  ou sur dispatch manuel. Il valide Contract, construit et teste avec le Core
  source sélectionné, puis publie les trois SHA qualifiés. Le run
  `47639421357` est la preuve historique de qualification de cette chaîne.
* **E5 — amplification assumée, conforme.** `sync-core-pin` rejoue la CI
  (candidate puis `main`) puis Pages : chaque run qualifie un commit distinct
  avec provenance vérifiée. Ce n'est pas une duplication de logique, c'est la
  chaîne de qualification. À conserver.
* **E6 — déjà conforme, aucune action.** Validation Contract du catalogue sans
  Core ; CI Core (`recipe-check`, `fast-checks`, `engine-tests`) sans
  catalogue officiel ; CI Contract sur exemples ; déploiement Pages sans
  rebuild avec vérification de provenance.

## Qualification acquise — Contract 1.2.0

La bascule coordonnée est terminée : Contract PR [#6](https://github.com/CookiGram/cookigram-contract/pull/6)
a publié `v1.2.0`, Core PR [#454](https://github.com/CookiGram/cookigram-core/pull/454)
a intégré le contrat et le builder hermétique, puis catalogue PR
[#671](https://github.com/CookiGram/cookigram/pull/671) a aligné les pins et
la documentation. Le merge catalogue est `88bc85a799ffd644646d0fc1cf6b351772322629`.

Les valeurs qualifiées actuelles sont Contract `1.2.0`, source
`bf7e88cf9347df94cea114ec7c7111f100849b47`, Core
`724df691abc318edc31ed6470862253c3b487dd7`, builder release `core-724df69`,
artefact `cookigram-builder-724df69.tar.gz`, SHA256
`81437ace50aec13f0ca81c21ff90c925079b3e80db3591fad0aae5ba55c99862`.
La version reste informative; `contract_source_sha` et le manifeste prouvent
l'identité du contrat embarqué.

Qualification initiale historique : Contract `47535254065`, CI Core
`47639088390`, instance tierce `47639088398`, compatibilité catalogue
`47639421357`, publication builder `47639389642`, CI catalogue `47643643017`
et Pages `47643728641`. Ces runs qualifient les SHAs de leur exécution, dont
le merge #671; ils ne remplacent pas la CI d'un commit ultérieur.

## Self-hosting tiers : chemin explicite et qualifié

Pour construire sa propre Cuisine sans secret ni dépendance privée :

```bash
# 1. Valider le catalogue avec le Contract public pinné (aucun secret Core)
CONTRACT_SHA=bf7e88cf9347df94cea114ec7c7111f100849b47
pip install "git+https://github.com/CookiGram/cookigram-contract.git@${CONTRACT_SHA}"
python -m cookigram_contract validate .

# 2. Télécharger le bundle public correspondant aux pins actuels
BUILDER_RELEASE=core-724df69
BUILDER_ARTIFACT=cookigram-builder-724df69.tar.gz
BUILDER_SHA256=81437ace50aec13f0ca81c21ff90c925079b3e80db3591fad0aae5ba55c99862
curl -fL "https://github.com/CookiGram/cookigram/releases/download/${BUILDER_RELEASE}/${BUILDER_ARTIFACT}" -o "/tmp/${BUILDER_ARTIFACT}"
printf '%s  %s\n' "$BUILDER_SHA256" "/tmp/${BUILDER_ARTIFACT}" | sha256sum --check
mkdir -p /tmp/cookigram-builder
tar -xzf "/tmp/${BUILDER_ARTIFACT}" -C /tmp/cookigram-builder
(cd /tmp/cookigram-builder && sha256sum --check SHA256SUMS)
CORE_SHA="$(tr -d '[:space:]' < .core-version)"
python scripts/check-pins.py --check-manifest /tmp/cookigram-builder/manifest.json \
  --core-sha "$CORE_SHA" --contract-source-sha "$CONTRACT_SHA"
python -m pip install "Jinja2==3.1.6" "PyYAML==6.0.2" "Pillow==11.3.0"
python -m pip install --no-index --no-deps \
  /tmp/cookigram-builder/cookigram_core-*.whl \
  /tmp/cookigram-builder/cookigram_contract-*.whl
# Le site statique doit toujours être construit avec ce builder vérifié.
python -m generator.build --content-dir . --output _site
```

Le POC multi-sources reste décrit dans `cookigram-core#248` (assemblage
`staging-content/`, collision = erreur explicite, aucun `latest` implicite).
L'identité déclarative / white-label relève de `cookigram-core#324` et la
frontière visuelle Core / instance de `CookiGram/cookigram#391` : ce document
ne les recouvre pas.

## Suites acquises

1. Core CI utilise les fixtures pour E2E; le catalogue officiel est testé
   séparément par `compat-catalog.yml`.
2. Core `compat-catalog.yml` est planifié chaque semaine, après publication
   réussie du builder et sur dispatch manuel.
3. La CI catalogue n'a plus `private-integration`; elle garde Contract,
   builder public qualifié, Pages, provenance et les deux gates
   `strict-atomic`.
4. Les PR Contract #6, Core #454 et Catalogue #671 ont coordonné Contract
   1.2.0, le bundle hermétique et les pins de publication réels.

## Décisions arrêtées (revue de maintenabilité, 2026-09-22)

Réutilise les issues existantes, sans doublon : #400, #404, #414, #391,
#393, #396, `cookigram-core#298`, `cookigram-core#318`.

* **D1 — source unique de provenance.** Le SHA fait foi, la version est
  décorative : `contract_source_sha` (SHA embarqué par le builder) est
  l'unique fait fonctionnel — résolution, manifeste, sync,
  `provenance.json`, vérification Pages. `contract_version` reste une
  étiquette informative lue depuis le bundle, jamais résolue ni comparée
  comme preuve. Soudure exigée : `CONTRACT_SHA == manifest.contract.source_sha`
  dans `ci.yml` et `sync-core-pin.yml`. Nommage canonique :
  `contract_source_sha` (pas de second champ `contract_sha`) ; #404 se
  résout en constatant cette couverture. Le bundle hermétique et la
  qualification Contract 1.2.0 sont acquis par Core #454 et Catalogue #671.
* **D2 — preuve source × corpus hors push.** La preuve « tel Core source
  construit tel catalogue » est conservée mais sort du push catalogue :
  domicile `compat-catalog.yml` côté Core (suites 1–2 ci-dessus), fréquence
  hebdomadaire et après publication réussie du builder. `private-integration` est
  supprimé; `qualified-pages-artifact` et `pages.yml` restent intacts. Le robot
  `sync-core-pin` est conservé (E5) ; en régime multi-agents, aucun second writer sur
  `.core-version` / `.builder.json` / `automation/core-pin`.
* **D3 — gate unique conservé, oracles partitionnés.** Le gate « corpus
  publiable » reste unique pour l'expérience contributeur ; l'oracle des
  surfaces générées et la QA à runners hétérogènes se partitionnent par
  frontière : le contenu n'oracle pas le rendu moteur (relève #391/#318),
  dureté des tests suivie en #414, visuels d'instance en #393/#396. Aucune
  nouvelle issue : chaque versant a déjà son porteur.
* **Non-décisions assumées.** snapshots et `prototype/` sandbox (couverts par
  #414) ; l'étiquette de version reste informative, le SHA Contract source
  reste l'identité probante.
