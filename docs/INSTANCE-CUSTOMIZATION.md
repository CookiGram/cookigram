# Créer une cuisine CookiGram indépendante

Ce guide montre un premier build reproductible d'une cuisine mono-source dans
un dépôt GitHub indépendant, sans accès au dépôt Core privé ni secret Core. Il
utilise Contract public et un bundle produit par le dépôt public
`CookiGram/cookigram`. Les pins sont un snapshot qualifié explicite, jamais une
référence `latest`.

Le smoke a été exécuté le 6 décembre 2026 avec Python 3.14 sur Linux x86_64.
Les wheels runtime de ce bundle sont pour Linux x86_64 et Python 3.14 ; sur une
autre plateforme, utilisez un bundle qualifié compatible. Prérequis : Bash,
Git, `curl`, `tar`, `sha256sum` et Python 3.14.

## 1. Créer le dépôt indépendant

Créez un dépôt GitHub vide pour votre cuisine, puis clonez-le :

```bash
git clone https://github.com/VOTRE-COMPTE/VOTRE-CUISINE.git
cd VOTRE-CUISINE
```

`site-config.yaml` est la seule source de l'identité de l'instance. Le guide
public sur [l'identité d'instance](INSTANCE-IDENTITY.md) précise son rôle et
ses limites. Le fixture public [`examples/minimal-content`](https://github.com/CookiGram/cookigram-contract/tree/bf7e88cf9347df94cea114ec7c7111f100849b47/examples/minimal-content)
du Contract épinglé montre son plus petit catalogue de contenu.

## 2. Enregistrer et exécuter le script vérifié

Exécutez le bloc complet ci-dessous depuis une session Bash, à la racine du
dépôt indépendant, après avoir remplacé l'URL exemple par l'URL canonique
réelle. Si votre terminal est dans Zsh, entrez d'abord dans Bash puis collez le
bloc complet. Il enregistre le script hors du dépôt (par défaut
`$HOME/.cache/cookigram-instance-smoke.sh`) puis le lance en mode `demo`. Le
bootstrap et le script appliquent `set -euo pipefail`; le script s'arrête à la
première erreur et utilise un répertoire `mktemp -d` neuf sous
`COOKIGRAM_TMPDIR` (par défaut le répertoire runtime utilisateur Linux, puis
`XDG_CACHE_HOME` ou `$HOME/.cache`) pour l'archive, le
bundle, les deux environnements Python et le site compilé. Aucun résultat d'une
exécution précédente n'est réutilisé.

```bash
#!/usr/bin/env bash
set -euo pipefail
SCRIPT_PATH="${COOKIGRAM_SCRIPT_PATH:-${XDG_CACHE_HOME:-$HOME/.cache}/cookigram-instance-smoke.sh}"
mkdir -p "$(dirname "$SCRIPT_PATH")"
if [[ -e "$SCRIPT_PATH" ]]; then
  printf 'Le script existe déjà, arrêt sans écrasement : %s\n' "$SCRIPT_PATH" >&2
  exit 1
fi
cat > "$SCRIPT_PATH" <<'INSTANCE_SCRIPT'
#!/usr/bin/env bash
set -euo pipefail

MODE="${COOKIGRAM_MODE:-demo}"
case "$MODE" in
  demo|build) ;;
  *) printf 'Mode inconnu : %s (attendu : demo ou build)\n' "$MODE" >&2; exit 2 ;;
esac

: "${SITE_URL:?Lancez avec SITE_URL=https://COMPTE.github.io/DEPOT}"
if [[ ! "$SITE_URL" =~ ^https?:// ]] || [[ "$SITE_URL" == *$'\n'* ]] || [[ "$SITE_URL" == *'"'* ]]; then
  echo 'SITE_URL doit être une URL HTTP(S) sans guillemet ni retour à la ligne.' >&2
  exit 2
fi
ROOT="$(pwd -P)"
if [[ "$(git rev-parse --show-toplevel)" != "$ROOT" ]]; then
  echo 'Lancez ce script depuis la racine du dépôt indépendant.' >&2
  exit 2
fi

TEMP_PARENT="${COOKIGRAM_TMPDIR:-${XDG_CACHE_HOME:-$HOME/.cache}}"
mkdir -p "$TEMP_PARENT"
RUN_DIR="$(mktemp -d "$TEMP_PARENT/cookigram-instance.XXXXXX")"
trap 'printf "Résultats et diagnostics conservés dans %s\\n" "$RUN_DIR" >&2' EXIT

RELEASE='core-724df69'
ARCHIVE_NAME='cookigram-builder-724df69.tar.gz'
ARCHIVE_SHA256='81437ace50aec13f0ca81c21ff90c925079b3e80db3591fad0aae5ba55c99862'
CORE_SHA='724df691abc318edc31ed6470862253c3b487dd7'
CONTRACT_VERSION='1.2.0'
CONTRACT_SHA='bf7e88cf9347df94cea114ec7c7111f100849b47'
CONTRACT_ARTIFACT='cookigram_contract-1.2.0-py3-none-any.whl'
CONTRACT_WHEEL_SHA256='8675a76efc1766eb5aba17f6c774d400544a07d8d22ba943bc36a36602655928'
ARCHIVE="$RUN_DIR/$ARCHIVE_NAME"
BUNDLE_DIR="$RUN_DIR/bundle"

# 1) Download to a unique path and authenticate the archive before extraction.
curl --fail --location --retry 3 --output "$ARCHIVE" \
  "https://github.com/CookiGram/cookigram/releases/download/$RELEASE/$ARCHIVE_NAME"
printf '%s  %s\n' "$ARCHIVE_SHA256" "$ARCHIVE" | sha256sum --check --status
echo 'Builder archive SHA-256: PASS'

# 2) Extract only after the archive hash passed; verify every bundled wheel.
mkdir "$BUNDLE_DIR"
tar -xzf "$ARCHIVE" -C "$BUNDLE_DIR"
(cd "$BUNDLE_DIR" && sha256sum --check --status SHA256SUMS)
echo 'Bundle SHA256SUMS: PASS'

# 3) Check the actual manifest and every component wheel against its digest.
EXPECTED_CORE_SHA="$CORE_SHA" \
EXPECTED_CONTRACT_SHA="$CONTRACT_SHA" \
EXPECTED_CONTRACT_VERSION="$CONTRACT_VERSION" \
EXPECTED_CONTRACT_ARTIFACT="$CONTRACT_ARTIFACT" \
EXPECTED_CONTRACT_WHEEL_SHA256="$CONTRACT_WHEEL_SHA256" \
BUNDLE_DIR="$BUNDLE_DIR" \
python3.14 - <<'PY'
import hashlib, json, os
from pathlib import Path

root = Path(os.environ['BUNDLE_DIR'])
m = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
assert m['schema_version'] == 1
assert m['core']['source_sha'] == os.environ['EXPECTED_CORE_SHA']
assert m['core']['version'] == '0.1.0'
assert m['core']['artifact'] == 'cookigram_core-0.1.0-py3-none-any.whl'
assert m['contract']['source_sha'] == os.environ['EXPECTED_CONTRACT_SHA']
assert m['contract']['version'] == os.environ['EXPECTED_CONTRACT_VERSION']
assert m['contract']['artifact'] == os.environ['EXPECTED_CONTRACT_ARTIFACT']
assert m['contract']['sha256'] == os.environ['EXPECTED_CONTRACT_WHEEL_SHA256']
for item in (m['core'], m['contract'], *m['runtime']):
    artifact = root / item['artifact']
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    assert digest == item['sha256'], (item['artifact'], digest, item['sha256'])
    print(item['identity'], item['artifact'], digest)
print('Bundle manifest and component wheel hashes: PASS')
PY

# No venv, package install, extraction, or build occurs before all checks above.
# The source Contract and builder Contract are installed into separate fresh venvs.
python3.14 -m venv "$RUN_DIR/venv-contract-source"
"$RUN_DIR/venv-contract-source/bin/python" -m pip install \
  'git+https://github.com/CookiGram/cookigram-contract.git@bf7e88cf9347df94cea114ec7c7111f100849b47'
"$RUN_DIR/venv-contract-source/bin/python" -c \
  "import importlib.metadata as m; assert m.version('cookigram-contract') == '$CONTRACT_VERSION'"

python3.14 -m venv "$RUN_DIR/venv-builder"
BUILDER_PYTHON="$RUN_DIR/venv-builder/bin/python"
if "$BUILDER_PYTHON" -c "import importlib.metadata as m; m.distribution('cookigram-contract')" >/dev/null 2>&1; then
  echo 'Le venv builder contenait déjà Contract : arrêt.' >&2
  exit 1
fi
echo 'Builder venv has no preinstalled Contract: PASS'
"$BUILDER_PYTHON" -m pip install --no-index --no-cache-dir --only-binary=:all: \
  --find-links "$BUNDLE_DIR" cookigram-core==0.1.0 cookigram-contract==1.2.0
"$BUILDER_PYTHON" - <<'PY'
import importlib.metadata as metadata
import sys
from pathlib import Path

venv = Path(sys.prefix).resolve()
for package, expected in (('cookigram-core', '0.1.0'), ('cookigram-contract', '1.2.0')):
    dist = metadata.distribution(package)
    assert dist.version == expected, (package, dist.version)
    location = Path(dist.locate_file('')).resolve()
    assert location.is_relative_to(venv), (package, location, venv)
    print(package, dist.version, location)
print('Builder packages come from the fresh bundle venv: PASS')
PY

# Build mode reads the caller's sources and fingerprints them before validation.
source_fingerprint() {
  SOURCE_ROOT="$ROOT" python3.14 - <<'PY'
import hashlib, os
from pathlib import Path
root = Path(os.environ['SOURCE_ROOT'])
h = hashlib.sha256()
for path in sorted(root.rglob('*')):
    rel = path.relative_to(root)
    if '.git' in rel.parts or not path.is_file():
        continue
    h.update(rel.as_posix().encode())
    h.update(b'\0')
    h.update(path.read_bytes())
print(h.hexdigest())
PY
}
if [[ "$MODE" == build ]]; then
  for path in site-config.yaml .gram/ingredients.yaml .gram/ingredient-provenance.yaml recipes; do
    if [[ ! -e "$path" ]]; then
      printf 'Source personnalisée requise en mode build : %s\n' "$path" >&2
      exit 1
    fi
  done
  SOURCE_FINGERPRINT_BEFORE="$(source_fingerprint)"
fi

# Demo mode alone creates the fixture, and refuses every overwrite.
if [[ "$MODE" == demo ]]; then
for path in site-config.yaml .gram/ingredients.yaml .gram/ingredient-provenance.yaml \
  recipes/fiche-demo.gram static/icons/icon.svg static/images/fiche-demo.webp; do
  if [[ -e "$path" ]]; then
    printf 'La cible existe déjà, arrêt sans écrasement : %s\n' "$path" >&2
    exit 1
  fi
done
mkdir -p recipes .gram static/icons static/images
cat > site-config.yaml <<EOF_CONFIG
site:
  name: Cuisine Démo
  tagline: Carnet de recettes personnel
  url: "$SITE_URL"
branding:
  logo: static/icons/icon.svg
  favicon: static/icons/icon.svg
theme:
  default: light
  available: [light]
illustrations:
  style: cuisine-demo-v1
EOF_CONFIG
cat > .gram/ingredients.yaml <<'EOF_INGREDIENTS'
ingredients: {}
EOF_INGREDIENTS
cat > .gram/ingredient-provenance.yaml <<'EOF_PROVENANCE'
ingredients: {}
EOF_PROVENANCE
cat > recipes/fiche-demo.gram <<'EOF_RECIPE'
---
title: Fiche de démonstration
portions: 1
prep_time: 1 min
total_time: 1 min
tags: [exemple]
source: Exemple original du dépôt de démonstration
author: Démo locale
image: images/fiche-demo.webp
image_credit:
  author: Démo locale
  source: Illustration locale créée par ce smoke
  license: CC0-1.0
scaling:
  enabled: false
  reason: Fiche structurelle sans recette culinaire.
---
[1 | Exemple] Fiche structurelle de démonstration, sans conseil culinaire.
EOF_RECIPE
cat > static/icons/icon.svg <<'EOF_ICON'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="Cuisine Démo">
  <rect width="64" height="64" rx="12" fill="#fffaf1"/>
  <path d="M16 20h32v5H16zm4 9h24v20H20zm7 5v10h10V34z" fill="#6b4f36"/>
</svg>
EOF_ICON

# Create the image before either Contract validation or the build.
"$BUILDER_PYTHON" - <<'PY'
from PIL import Image
Image.new('RGB', (1, 1), 'white').save('static/images/fiche-demo.webp', 'WEBP')
PY
fi

# Validate identical content separately with Contract from source and bundle.
"$RUN_DIR/venv-contract-source/bin/python" -m cookigram_contract validate .
"$BUILDER_PYTHON" -m cookigram_contract validate .

# Build outside the checkout with the exact pins checked against the manifest.
SITE_OUTPUT="$RUN_DIR/site-output"
[[ ! -e "$SITE_OUTPUT" ]]
COOKIGRAM_CORE_SHA="$CORE_SHA" \
COOKIGRAM_CONTRACT_SHA="$CONTRACT_SHA" \
COOKIGRAM_CONTRACT_ARTIFACT="$CONTRACT_ARTIFACT" \
COOKIGRAM_CONTRACT_SHA256="$CONTRACT_WHEEL_SHA256" \
  "$RUN_DIR/venv-builder/bin/cookigram" build \
    --content-dir "$ROOT" --output "$SITE_OUTPUT" --site-url "$SITE_URL"

# Verify generated surfaces and effective D1 provenance, not a stale output.
SITE_OUTPUT="$SITE_OUTPUT" \
EXPECTED_CORE_SHA="$CORE_SHA" \
EXPECTED_CONTRACT_SHA="$CONTRACT_SHA" \
EXPECTED_CONTRACT_ARTIFACT="$CONTRACT_ARTIFACT" \
EXPECTED_CONTRACT_WHEEL_SHA256="$CONTRACT_WHEEL_SHA256" \
VERIFY_MODE="$MODE" \
python3.14 - <<'PY'
import json, os, re
from pathlib import Path

site = Path(os.environ['SITE_OUTPUT'])
p = json.loads((site / 'provenance.json').read_text(encoding='utf-8'))
assert re.fullmatch(r'[0-9a-f]{64}', p['content_sha'])
assert p['core_sha'] == os.environ['EXPECTED_CORE_SHA']
assert p['contract_version'] == '1.2.0'
assert p['contract_source_sha'] == os.environ['EXPECTED_CONTRACT_SHA']
assert p['contract_artifact'] == os.environ['EXPECTED_CONTRACT_ARTIFACT']
assert p['contract_sha256'] == os.environ['EXPECTED_CONTRACT_WHEEL_SHA256']
for relative in ('index.html', 'assets/app.js', 'sw.js', 'provenance.json'):
    assert (site / relative).is_file(), relative
recipe_pages = list((site / 'recipes').glob('*/index.html'))
assert recipe_pages, 'aucune page de recette générée'
assert any(item.is_file() for item in (site / 'assets').rglob('*'))
if os.environ['VERIFY_MODE'] == 'demo':
    for relative in (
        'recipes/fiche-demo/index.html',
        'assets/icons/icon.svg',
        'assets/images/fiche-demo.webp',
    ):
        assert (site / relative).is_file(), relative
    assert 'Cuisine Démo' in (site / 'index.html').read_text(encoding='utf-8')
    assert 'Fiche de démonstration' in (site / 'recipes/fiche-demo/index.html').read_text(encoding='utf-8')
print(json.dumps(p, indent=2, ensure_ascii=False))
print('Generated generic surfaces and pinned D1 provenance: PASS')
PY
if [[ "$MODE" == build ]]; then
  SOURCE_FINGERPRINT_AFTER="$(source_fingerprint)"
  [[ "$SOURCE_FINGERPRINT_BEFORE" == "$SOURCE_FINGERPRINT_AFTER" ]]
  printf 'Sources inchangées : %s\n' "$SOURCE_FINGERPRINT_AFTER"
fi
printf 'Build vérifié. Site temporaire neuf : %s\n' "$SITE_OUTPUT"
INSTANCE_SCRIPT
chmod 700 "$SCRIPT_PATH"
COOKIGRAM_TMPDIR="${COOKIGRAM_TMPDIR:-${XDG_RUNTIME_DIR:-/run/user/$(id -u)}}" \
TMPDIR="${COOKIGRAM_TMPDIR:-${XDG_RUNTIME_DIR:-/run/user/$(id -u)}}" \
TMPPREFIX="${COOKIGRAM_TMPDIR:-${XDG_RUNTIME_DIR:-/run/user/$(id -u)}}/zsh-heredoc." \
COOKIGRAM_MODE=demo SITE_URL=https://VOTRE-COMPTE.github.io/VOTRE-CUISINE \
  bash "$SCRIPT_PATH"
```

Le script vérifie l'archive avant extraction, puis `SHA256SUMS`, chaque wheel et
les identités source du manifeste réel avant de créer les venvs ou d'installer
quoi que ce soit. Une différence arrête le script : aucune extraction,
installation ou compilation du bundle ne suit un échec d'empreinte. Les deux
validations utilisent des environnements neufs distincts : l'un installe
Contract depuis le SHA source public, l'autre prouve l'absence de Contract
préinstallé puis installe uniquement les wheels vérifiés avec `--no-index`.

En mode `demo`, le script refuse d'écraser les chemins de la fiche structurelle
et de ses assets originaux, puis vérifie explicitement son nom, son slug et ses
assets. En mode `build`, il ne crée ni ne modifie de source : il exige les
fichiers personnalisés existants, exécute les deux validations et vérifie que
l'empreinte de tout le contenu reste identique avant et après le build. Les
assertions de sortie sont génériques (page d'accueil, JavaScript, service
worker, au moins une page recette et provenance D1 épinglée), sans imposer le
nom, le slug ou les assets de la démo.

Le builder enrichit `provenance.json` avec les champs D1 Contract. Le script
vérifie ces pins effectifs et les surfaces générées contre le manifeste. Le
`verify-output` strict de Contract attend la forme minimale à trois champs et
n'est pas le contrôle approprié pour cette provenance enrichie.

## 3. Pins de ce snapshot qualifié

| Élément | Pin |
| --- | --- |
| Release publique productrice | `CookiGram/cookigram` · `core-724df69` |
| Archive | `cookigram-builder-724df69.tar.gz` |
| SHA-256 de l'archive | `81437ace50aec13f0ca81c21ff90c925079b3e80db3591fad0aae5ba55c99862` |
| Core source SHA | `724df691abc318edc31ed6470862253c3b487dd7` |
| Contract | `1.2.0` |
| Contract source SHA | `bf7e88cf9347df94cea114ec7c7111f100849b47` |
| Contract wheel SHA-256 du manifeste | `8675a76efc1766eb5aba17f6c774d400544a07d8d22ba943bc36a36602655928` |

Le builder est téléchargé depuis la release du dépôt producteur public, jamais
depuis le dépôt consommateur ou un checkout Core privé. Pour adopter un
snapshot plus récent, qualifiez ensemble sa release, archive, SHA, manifeste et
source Contract, puis mettez à jour explicitement tous les pins. Ne changez pas
les pins du catalogue officiel.

## 4. Reconstruire après personnalisation; publication séparée

Après avoir remplacé la fiche démo par votre identité, vos recettes, ingrédients
et assets validés, exécutez le même script en mode `build` depuis la racine du
dépôt indépendant. Cette commande n'initialise aucun fichier source et ne
déploie rien :

```bash
SCRIPT_PATH="${COOKIGRAM_SCRIPT_PATH:-${XDG_CACHE_HOME:-$HOME/.cache}/cookigram-instance-smoke.sh}"
COOKIGRAM_TMPDIR="${COOKIGRAM_TMPDIR:-${XDG_RUNTIME_DIR:-/run/user/$(id -u)}}"
TMPDIR="$COOKIGRAM_TMPDIR" TMPPREFIX="$COOKIGRAM_TMPDIR/zsh-heredoc." \
COOKIGRAM_TMPDIR="$COOKIGRAM_TMPDIR" \
COOKIGRAM_MODE=build SITE_URL=https://VOTRE-COMPTE.github.io/VOTRE-CUISINE \
  bash "$SCRIPT_PATH"
```

Le script affiche le chemin absolu du site temporaire vérifié dans un
répertoire neuf. Inspectez cet artefact et sa provenance avant d'activer
séparément une publication statique. La publication réelle n'est pas couverte
par ce smoke.

Pour publier ultérieurement, copiez le chemin exact affiché comme
`SITE_OUTPUT`, puis exécutez depuis la racine du dépôt :

```bash
SITE_OUTPUT=/chemin/absolu/affiche/par/le/script/site-output
test -f "$SITE_OUTPUT/provenance.json"
mkdir -p docs
cp -a "$SITE_OUTPUT/." docs/
git add docs
git commit -m 'Publish initial CookiGram instance'
git push origin main
```

Activez ensuite **Settings → Pages → Deploy from a branch**, branche `main`,
dossier `/docs`. Vérifiez le déploiement, la page,
les assets et l'URL dans un navigateur. Aucun dépôt tiers ni déploiement n'est
créé par ce guide. GitHub Pages ne garantit ni confidentialité ni `noindex`;
ne publiez pas de contenu privé.

Un build local prouve que le contenu et le bundle fonctionnent ensemble, mais
ne qualifie pas une exécution CI tierce et ne garantit pas un déploiement Pages
réel. La cuisine indépendante reste responsable des sources, droits d'images,
données d'ingrédients, URL canonique et maintenance de ses pins.
