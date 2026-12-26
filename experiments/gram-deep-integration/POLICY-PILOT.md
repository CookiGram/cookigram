# Pilote supplémentaire : séparer les contraintes CookiGram du texte Gram

**Expérience non activable, complément au pilote de rédaction native (Draft #688 / Core #471).** Le texte natif et ses sorties restent ceux de Gram 1.7.2. Les règles qui appartiennent à CookiGram ne sont pas ajoutées au langage ni au fork amont. L'original et le reçu conservent leurs empreintes ; rien n'est changé dans les recettes, le Core, les données ingrédients, les pins, le site, la garde ou la CI.

## Contrat proposé, version 1

Le fichier [recipe-constraints-v1.json](recipe-constraints-v1.json) est généré depuis les sources immuables des 12 recettes du pilote, non rédigé deux fois. Il est lié par digest source et digest de chaque méthode native. Version de schéma `cookigram.recipe-constraints` / `1`. Champs métier distincts des instructions Gram :

| Champ | Sens et validation |
|---|---|
| `enabled` | Booléen exact ; false verrouille les portions de base |
| `base` | Entier positif, jamais implicite |
| `min`, `max` | Bornes déclarées, entiers positifs ou null si inconnues ; min ≤ base ≤ max |
| `step` | Entier positif, pas ancré sur base (comme les incréments du sélecteur Core) |
| `mode` | Borné / base seule désactivée / base seule bornes absentes |
| `bound_source` | Clefs sources et éventuels defaults explicités ; jamais une capacité mesurée |
| `source_sha256`, `source_blob`, `methods` | Identité exacte de la recette et méthodes (ID / fichier / empreinte) |

Exemple : poulet aux lentilles `enabled=true, base=5, min=2, max=8, step=1`. L'entrée 10 échoue **avant le démarrage du CLI**. Les facteurs 0,4 et 1,6 sont calculés seulement après admission de 2 et 8. Les entiers booléens, chaînes, flottants, négatifs, hors bornes et hors pas sont refusés ; aucun clamp ni réécriture silencieuse.

- 7 recettes à bornes explicites (9 méthodes) ; 4 désactivées ; 1 avec bornes absentes (croquettes). Pour cette dernière, `enabled=true` reste vrai dans la donnée source, `min/max=null` et la politique expérimentale autorise **uniquement base=4** jusqu'à qualification des bornes. Aucun 1–12 supposé. Pour les désactivées : base seule, raison conservée dans la source/reçu.
- L'air fryer déclare les anciennes clefs `min: 2, max: 6`. Le parseur Core épinglé ignore ces deux noms et produit 1–12 ; le fichier de contraintes conserve **l'intention explicite** 2–6 en signalant les clefs historiques. Si clefs canonique et historique coexistent et divergent, refus de métadonnée. Ceci n'est pas une modification du comportement publié ; choix Owner avant migration, recenser l'ensemble des cas legacy.
- Le pas est ancré au nombre de portions de base, pas à la borne minimale ; le test synthétique base=5 pas=2 min=2 refuse 2, accepte 3. Le Core UI actuel incrémente depuis la base mais son stockage historique peut contenir un nombre hors grille : le nouveau contrat ne doit pas interpréter ce dernier comme une autorisation.
- Les variantes d'une recette partagent ici ses contraintes. Une future variante déclarant son propre scaling/portions est explicitement refusée par le pilote, sans propagation implicite de règle. Contraintes appareil/masse unitaire/volume, méthodes et temps restent à spécifier indépendamment. Aucun appareil n'est déclaré capable de réaliser automatiquement une quantité autorisée.

### Deux validations indépendantes

1. Vérifier version, identités de source/méthode, empreintes et contraintes ; valider portions **avant** de lancer Gram ; si refuse, aucune invocation, aucun fichier de sortie créé.
2. Sur entrée admise, vérifier CLI exact 1.7.2, `check --strict --skip-db`, puis `build` hors process seulement si strict passe. Contrôler identité de la sortie et portions ; par méthode, comparer timers et structure au Core public épinglé. Une admission métier n'est ni une approbation culinaire ni une équivalence. Les deux méthodes basquaises admises à leur base 4 restent strictement refusées par Gram pour pièces + masse ; aucun build n'est lancé. Pas de correction automatique de composition/quantité.

Le code `policy_pilot.py` est une **preuve expérimentale** de séparation et un banc de qualification, pas le futur point d'entrée de production. Une UI ou API devrait appliquer ce contrat avant toute opération réelle d'échelle ; il ne suffit pas d'afficher le champ dans un formulaire.

## Compte à rebours : politique séparée du planning

Ne jamais remplacer `~{20-25 min}` par `~{25 min}` dans la fiche. Les bornes font partie de la recette. Le consommateur CookiGram peut exposer, séparément :

- le libellé original, bornes typées en secondes ;
- le nominal Gram pour diagnostic (22,5 / 8,5 min ici) ;
- le compte à rebours choisi **max** (25 / 10 min), conforme aux valeurs Core oracle ;
- l'identité stable de macro, ordinal de paragraphe, ordinal timer et version `core-countdown-upper-bound-v1`.

Cette vue ne modifie aucun jeton Gram, scheduler, métrique ni temps déclaré. Bornes source et natives doivent être exactement comparables en secondes, positives, dans le bon ordre et identiques ; le compte à rebours ne passe que s'il rejoint le Core épinglé. La seule tolérance (1e-8 s) sert au **nominal minutes** binaire du CLI pour les durées en secondes (p. ex. 5 s → 0,08333… min) et ne se propage pas aux endpoints. Une moyenne fractionnaire (p. ex. 1–2 s → 1,5 s) reste visible au diagnostic. Format composé non qualifié (4 min 50 s), unité inconnue, endpoint perdu, Core divergent : refus explicite plutôt qu'interprétation de la durée. Cette couverture bornée est intentionnelle ; le Core supporte par ailleurs certains formats composés à préserver dans une extension future.

## Mesure sur la vraie CLI 1.7.2

[policy-evidence.json](policy-evidence.json) : 26 demandes, dont les 14 méthodes d'origine à leur portion de base.

| Cas | Résultat |
|---|---|
| Poulet, 2 / 5 / 8 | Builds pass, lentilles 150 / 375 / 600 g ; 5 timers identiques aux trois échelles |
| Poulet, 10 / 1 | Refus `outside-bounds`, 0 appel CLI |
| Rôti Varoma, base 4 / 8 | Base diagnostiquée ; 8 `scaling-disabled`, 0 appel |
| Mayonnaise deux méthodes, 3 | `off-step`, 0 appel pour chacune ; base 4 diagnostiquée |
| Air fryer, 6 / 7 | 6 diagnostiqué ; 7 `outside-bounds`, 0 appel |
| Croquettes, 5 | `missing-explicit-bounds`, 0 appel |
| Overnight oats, 4 / 5 | 4 diagnostiqué ; 5 `outside-bounds`, 0 appel |
| Basquaise, base 4, deux méthodes | Strict refuse la quantité ambiguë intacte ; aucun build |

**16 builds diagnostics, 8 refus avant tout appel à Gram, 2 refus par checker natif sans build** (52 commandes CLI effectives : 16 × version/check/build + 2 × version/check). 33/33 comptes à rebours de base correspondent maintenant au Core indépendamment de la moyenne native. Pour les deux fourchettes : 1200–1500 / 420–600 secondes conservées, comptes à rebours 1500/600 ; nominaux Gram 1350/510. **Les 12/12 totaux métriques Gram restent différents des durées déclarées, et métriques/ordonnanceurs sont strictement identiques à la première expérience.** Par exemple poulet 65 min déclaré, 92 min métrique, 96 min ordonnanceur ; ne pas présenter le succès des comptes à rebours comme un correctif Planner.

22 tests unitaires locaux (7 existants + 15 nouveaux), Ruff pass, refus par mock avec zéro appel et aucun répertoire de travail, altération de borne/version détectée, moteur réel en CLI. Pas de test navigateur/appareil, pas de test sur une session cuisine existante, pas de nouvelle validation culinaire ni calcul nutritionnel.

## Coût et bénéfice durable

- +10 257 octets pour le fichier de contraintes des 12 fiches, environ 855 octets/fiche et 24,1 % des 42 548 octets sources, en incluant chaque SHA et référence native. Il est **généré**, pas nécessairement édité à la main. Le fichier normatif minimal pourrait ne garder que les cinq règles et version, l'identité restant dans un manifeste de compilation. Pour comparer à l'audit initial (~272 k de reçus/index), distinguer le petit contrat d'entrée des preuves détaillées de qualification.
- Les refus explicites 8/26 améliorent la discipline de validation sur ces cas choisis ; ce n'est pas un taux dans le corpus ou chez l'utilisateur. Ils empêchent des échelles non qualifiées, et les 2 erreurs natives restent visibles. Le test réel qui manquait dans Gram seul est fourni sans modifier son code.
- Environ 20 s observées (26 demandes isolées, 52 invocations version/check/build). Ce n'est pas un benchmark comparatif contre le précédent build en lot ou une estimation de coût par vraie recette.
- L'adaptateur doit rester **petit** et composé de règles métier stables, non réimplémenter la sémantique de Gram. Le script inclut surtout un harnais de mesure et comparaison. Versionner le contrat séparément de Gram permet une montée de version amont qualifiée par golden tests. Pas de double maintenance manuelle Gram + format CookiGram actuel dans une future réécriture : le fichier de contraintes deviendrait la source normative des seules règles métier adoptées, après décision ; aujourd'hui il dérive des sources existantes.
- La divergence totale de durée, 15 quantités incomparables / 2 divergences composées du premier pilote, limites physiques appareils, variantes interactives/concurrence, listes de courses/nutrition, aides et états Cuisiner restent bloquants. Comparer les contrôles réellement utiles et les heures de maintenance/revue avant de généraliser. Si les différences exigent un second moteur ou si l'adaptateur masque des erreurs, préférer le diagnostic/linter.

## Reproduire

Même environnement isolé et mêmes versions/artefacts publics contrôlés que [le premier pilote](README.md) ; aucun installateur ou configuration nouvelle dans le catalogue. Avec `REPO`, `E="$REPO/experiments/gram-deep-integration"`, `WORK` neuf hors dépôt et `GRAM_CLI` exact ; PYTHONPATH isolé avec les roues publiques vérifiées :

~~~sh
python3 "$E/policy_pilot.py" derive --repo "$REPO" --pilot-dir "$E" > /chemin/isole/constraints.json
# Comparer au fichier commis sans l'écraser :
cmp /chemin/isole/constraints.json "$E/recipe-constraints-v1.json"
python3 "$E/policy_pilot.py" verify --repo "$REPO" --pilot-dir "$E"
(cd "$E" && python3 -m unittest -q test_pilot.py test_policy_pilot.py)
python3 "$E/policy_pilot.py" qualify --repo "$REPO" --pilot-dir "$E" --work-dir "$WORK" --gram-cli "$GRAM_CLI"
~~~

**NO-GO réécriture exhaustive/activation :** cette expérience démontre un format séparé utile et ses garde-fous sur l'échantillon seulement. Revoir la politique base-only si bornes manquantes, l'interprétation legacy et le pas plus strict avec le Human Owner. Qualifier les autres règles, effets utilisateurs et migrations avant toute fusion.

## Témoin négatif : ne pas imbriquer les contraintes dans le frontmatter Gram

Documentation amont au tag/commit `b00cb812fced7059bdb57f46c25e78673c30a4ce`, `packages/docs/src/content/docs/docs/reference/syntax/document-structure.mdx:19` et `packages/docs/src/content/docs/docs/reference/api/warnings.mdx:298` : Gram ne documente que les lignes plates ; une ligne indentée devrait rendre le bloc illisible. **La CLI réelle 1.7.2 testée a un comportement différent et plus insidieux** : les sous-clés `key: value` sont aplaties et deviennent des clés globales en chaînes, sans diagnostic. Ne pas prendre ce succès comme support d'un objet YAML.

Trois témoins indépendants, sur des copies jetables du même fichier poulet natif, sans modification de source/sidecar. Aucun nom fictif n'est publié comme recette :

| Cas | Strict / build | Sortie observée |
|---|---|---|
| Témoin natif exact | 0 / 0, aucun avertissement | titre réel, portions `'5'`, langue `'fr'` |
| Bloc indenté `cookigram_constraints:` (enabled/base/min/max/step/version) | 0 / 0, aucun avertissement | clé `cookigram_constraints: ''`, clés `enabled: 'true'`, `base: '5'`, `min: '2'`, `max: '8'`, `step: '1'`, `version: '1'` au niveau racine ; aucun objet typé |
| Collision volontaire, ajout indenté `title: SYNTHETIC COLLISION`, `portions: 99`, `language: en` en fin de frontmatter | 0 / 0, aucun avertissement | titre **SYNTHETIC COLLISION**, portions **99**, langue **en** écrasent les valeurs réelles |

Ce dernier cas est une corruption de métadonnée artificielle sur une copie de test, pas une recette valide ni une mesure de capacité. Le test négatif appelle volontairement la CLI brute uniquement dans l'environnement jetable ; le wrapper métier vérifie SHA de la méthode et identité/portions. Le fichier natif normal est bit-identique à son original après les trois cas. Les champs plats d'identité du premier pilote sont des références informatives de comparaison, **pas** des contraintes d'exécution. Aucun nouveau champ natif ou namespacé n'est ajouté par ce pilote. La base `portions` native reste présente, vérifiée et cohérente avec `base` du sidecar.

Reproduction (même CLI et même checkout que ci-dessus, WORK2 nouveau répertoire hors dépôt) :

~~~sh
python3 "$E/frontmatter_witness.py" --repo "$REPO" --pilot-dir "$E" --work-dir "$WORK2" --gram-cli "$GRAM_CLI"
~~~

[frontmatter-evidence.json](frontmatter-evidence.json) consigne les SHA des trois entrées/sorties, clés et valeurs, et les checks sans avertissement. **Conclusion renforcée :** refuser les contraintes imbriquées dans Gram, préférer le sidecar CookiGram versionné avec identité vérifiée. Le choix reste indépendant du parseur amont et des autres conditions de migration.
