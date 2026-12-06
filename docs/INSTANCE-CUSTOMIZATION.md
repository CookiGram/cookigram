# Créer une cuisine CookiGram indépendante

Ce guide décrit un premier build reproductible d'une cuisine mono-source,
depuis un dépôt GitHub indépendant, sans accès au dépôt Core privé ni secret
Core. Il réutilise le contrat public et un bundle de build publié par
`CookiGram/cookigram`. Ce snapshot est volontairement figé : il ne suit pas une
référence `latest`.

Le parcours a été exécuté le 6 décembre 2026 avec Python 3.14 sur Linux x86_64.
Le bundle qualifié contient des wheels pour cette plateforme ; un autre système
doit utiliser un bundle qualifié qui fournit ses propres wheels compatibles.

## 1. Créer le dépôt et le contenu

Créez un dépôt GitHub vide pour votre cuisine, puis clonez-le. Le dépôt
consommateur contient vos recettes, leurs données d'ingrédients, les images et
la configuration identitaire. `site-config.yaml` est l'unique source de cette
identité : ne créez pas de seconde configuration pour le même nom, logo ou URL.
Le rôle et les limites de cette configuration sont précisés dans le guide
public sur [l'identité d'instance](INSTANCE-IDENTITY.md).

```bash
git clone https://github.com/VOTRE-COMPTE/VOTRE-CUISINE.git
cd VOTRE-CUISINE
mkdir -p recipes .gram static/images
```

Pour comprendre la forme d'un petit catalogue, consultez le fixture public
[`examples/minimal-content`](https://github.com/PierreCsn/cookigram-contract/tree/bf7e88cf9347df94cea114ec7c7111f100849b47/examples/minimal-content)
du Contract épinglé. Il fournit `site_url` ; le Core accepte aussi la
configuration identitaire ci-dessous dans le même `site-config.yaml`.

```yaml
# site-config.yaml
site:
  name: Cuisine Démo
  tagline: Carnet de recettes personnel
  url: https://VOTRE-COMPTE.github.io/VOTRE-CUISINE
branding:
  logo: static/icons/icon.svg
  favicon: static/icons/icon.svg
theme:
  default: light
  available: [light]
illustrations:
  style: cuisine-demo-v1
```

Si vous n'avez pas encore d'ingrédients, ces deux fichiers vides mais
structurellement valides suffisent pour une recette sans référence
`@ingrédient{quantité}` :

```yaml
# .gram/ingredients.yaml
ingredients: {}
```

```yaml
# .gram/ingredient-provenance.yaml
ingredients: {}
```

Une recette `.gram` doit notamment déclarer sa source, son auteur, son image et
la licence réelle de cette image. Exemple structurel sans recette culinaire :

```gram
---
title: Fiche de démonstration
portions: 1
prep_time: 1 min
total_time: 1 min
tags: [exemple]
source: Exemple original du dépôt de démonstration
author: Votre nom
image: images/fiche-demo.webp
image_credit:
  author: Votre nom
  source: Illustration locale créée pour la démonstration
  license: CC0-1.0
scaling:
  enabled: false
  reason: Fiche structurelle de démonstration.
---
[1 | Exemple] Remplacez cette consigne par une étape vérifiable.
```

Enregistrez-la sous `recipes/fiche-demo.gram`. Placez à
`static/images/fiche-demo.webp` une image originale dont vous avez les droits,
puis renseignez honnêtement l'auteur, la source et la licence dans le
frontmatter. Remplacez cette fiche par une vraie recette avant de publier.

## 2. Valider le contenu avec Contract

Le Contrat est public et peut valider le dépôt avant l'installation du builder.
Installez la version source immuable dans un environnement isolé :

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install \
  'git+https://github.com/PierreCsn/cookigram-contract.git@bf7e88cf9347df94cea114ec7c7111f100849b47'
.venv/bin/python -m cookigram_contract validate .
```

`OK` confirme la conformité Contract. Les erreurs indiquent le chemin et le
champ à corriger. Une nouvelle clé d'ingrédient utilisée dans une recette doit
être présente dans `.gram/ingredients.yaml` et avoir sa provenance dans
`.gram/ingredient-provenance.yaml`; ne devinez pas une valeur nutritionnelle.

## 3. Télécharger et vérifier un builder public

Le bundle provient de la release publique du dépôt producteur
`CookiGram/cookigram` — jamais du dépôt consommateur et jamais d'un checkout
Core privé. Les pins de cet exemple sont le snapshot qualifié suivant :

| Élément | Pin |
| --- | --- |
| Release | `core-724df69` |
| Archive | `cookigram-builder-724df69.tar.gz` |
| SHA-256 de l'archive | `81437ace50aec13f0ca81c21ff90c925079b3e80db3591fad0aae5ba55c99862` |
| Core source SHA | `724df691abc318edc31ed6470862253c3b487dd7` |
| Contract | `1.2.0` |
| Contract source SHA | `bf7e88cf9347df94cea114ec7c7111f100849b47` |

Téléchargez l'archive à cette release exacte, vérifiez son empreinte avant
l'extraction, puis contrôlez chaque wheel avec le `SHA256SUMS` embarqué :

```bash
curl --fail --location --output /tmp/cookigram-builder.tar.gz \
  https://github.com/CookiGram/cookigram/releases/download/core-724df69/cookigram-builder-724df69.tar.gz
echo '81437ace50aec13f0ca81c21ff90c925079b3e80db3591fad0aae5ba55c99862  /tmp/cookigram-builder.tar.gz' | sha256sum --check
mkdir -p /tmp/cookigram-builder
tar -xzf /tmp/cookigram-builder.tar.gz -C /tmp/cookigram-builder
(cd /tmp/cookigram-builder && sha256sum --check SHA256SUMS)
```

Ne vous arrêtez pas au nom de la release : vérifiez les deux identités dans le
manifeste extrait, ainsi que les empreintes des wheels déclarées par ce
manifeste. Pour ce snapshot, le manifeste annonce le wheel Core
`cookigram_core-0.1.0-py3-none-any.whl` et le wheel Contract
`cookigram_contract-1.2.0-py3-none-any.whl` :

```bash
python - <<'PY'
import hashlib, json
from pathlib import Path

root = Path('/tmp/cookigram-builder')
m = json.loads((root / 'manifest.json').read_text())
assert m['core']['source_sha'] == '724df691abc318edc31ed6470862253c3b487dd7'
assert m['contract']['source_sha'] == 'bf7e88cf9347df94cea114ec7c7111f100849b47'
for component in ('core', 'contract'):
    item = m[component]
    digest = hashlib.sha256((root / item['artifact']).read_bytes()).hexdigest()
    assert digest == item['sha256'], (component, digest, item['sha256'])
    print(component, item['artifact'], digest)
print('Bundle manifest: PASS')
PY
```

Toute différence est un arrêt : n'installez pas l'archive. Pour adopter un
snapshot plus récent, qualifiez ses release, archive, SHA, manifeste et source
Contract ensemble, puis mettez à jour explicitement tous les pins. N'utilisez
pas `latest` et ne modifiez pas les pins du catalogue officiel.

## 4. Installer hors checkout et construire

Le bundle contient le Core, Contract et ses wheels runtime. Installez-les sans
index de paquets ni dépendance au dépôt catalogue :

```bash
.venv/bin/python -m pip install --no-index --find-links /tmp/cookigram-builder \
  cookigram-core==0.1.0 cookigram-contract==1.2.0
```

Pour reproduire le smoke sans emprunter une illustration existante, ce pixel
WebP blanc est généré localement par Pillow. Il est uniquement un substitut de
démonstration ; fournissez une illustration de recette réelle avant publication.

```bash
.venv/bin/python - <<'PY'
from PIL import Image
Image.new('RGB', (1, 1), 'white').save('static/images/fiche-demo.webp', 'WEBP')
PY
```

Lancez les contrôles et le build depuis la racine de votre cuisine :

```bash
.venv/bin/python -m cookigram_contract validate .
COOKIGRAM_CORE_SHA=724df691abc318edc31ed6470862253c3b487dd7 \
COOKIGRAM_CONTRACT_SHA=bf7e88cf9347df94cea114ec7c7111f100849b47 \
COOKIGRAM_CONTRACT_ARTIFACT=cookigram_contract-1.2.0-py3-none-any.whl \
COOKIGRAM_CONTRACT_SHA256=8675a76efc1766eb5aba17f6c774d400544a07d8d22ba943bc36a36602655928 \
  .venv/bin/cookigram build --content-dir . --output _site \
    --site-url https://VOTRE-COMPTE.github.io/VOTRE-CUISINE
python - <<'PY'
import json, re
from pathlib import Path

site = Path('_site')
p = json.loads((site / 'provenance.json').read_text())
assert re.fullmatch(r'[0-9a-f]{64}', p['content_sha'])
assert p['core_sha'] == '724df691abc318edc31ed6470862253c3b487dd7'
assert p['contract_version'] == '1.2.0'
assert p['contract_source_sha'] == 'bf7e88cf9347df94cea114ec7c7111f100849b47'
assert p['contract_artifact'] == 'cookigram_contract-1.2.0-py3-none-any.whl'
assert p['contract_sha256'] == '8675a76efc1766eb5aba17f6c774d400544a07d8d22ba943bc36a36602655928'
for path in ('index.html', 'recipes/fiche-demo/index.html', 'assets/app.js', 'sw.js'):
    assert (site / path).is_file(), path
print('Build output and pinned provenance: PASS')
PY
```

Inspectez `_site/index.html`, la page
`_site/recipes/fiche-demo/index.html` et `provenance.json`. La provenance doit
indiquer le SHA Core `724df691…`, le SHA source Contract
`bf7e88cf…`, l'artefact Contract exact et son SHA-256 issu du manifeste. Le
`content_sha` identifie les fichiers d'entrée de votre build. Le builder ajoute
les champs de provenance D1 au schéma minimal de sortie Contract ; vérifiez ces
champs contre le manifeste comme ci-dessus. Un build local prouve que ce
contenu et ce bundle fonctionnent ensemble ; il ne constitue pas une attestation
CI GitHub.

## 5. Activer une publication GitHub Pages (étape distincte)

Le build et la vérification ci-dessus ne publient rien. Pour publier, copiez
l'artefact vérifié dans le dossier Pages du dépôt indépendant, committez-le,
puis choisissez dans **Settings → Pages** la source **Deploy from a branch**,
la branche `main` et le dossier `/docs` :

```bash
mkdir -p docs
cp -a _site/. docs/
git add site-config.yaml recipes .gram static/images docs
git commit -m 'Publish initial CookiGram instance'
git push origin main
```

Confirmez ensuite dans Settings → Pages que GitHub a terminé le déploiement et
ouvrez l'URL publiée pour vérifier la page d'accueil, la recette, l'image et
les chemins des assets. Une autre automatisation GitHub Actions peut être
ajoutée plus tard, mais elle n'est pas nécessaire pour ce premier parcours.
Cette preuve locale n'atteste pas un déploiement tiers réussi. GitHub Pages ne
garantit ni confidentialité ni `noindex`; n'y publiez pas de contenu privé.

## Limites

- La CI et Pages du catalogue officiel utilisent leur propre builder épinglé;
  elles ne sont pas modifiées par ce guide.
- Le dépôt tiers reste responsable de ses recettes, sources, droits d'images,
  URL canonique et maintenance des pins.
- Le guide ne crée pas de dépôt externe, ne déploie pas de site et n'automatise
  aucun contact avec CookiGram.
