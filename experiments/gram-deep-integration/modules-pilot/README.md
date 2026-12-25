# #438 — Sous-recette canonique : chimichurri coriandre / gingembre

**EXPÉRIENCE NON ACTIVABLE.** Extension de [catalogue #688](https://github.com/CookiGram/cookigram/pull/688), en lien avec [Core #438](https://github.com/CookiGram/cookigram-core/issues/438) et [Core #471](https://github.com/CookiGram/cookigram-core/pull/471). Ni nouveau plat publiable, ni modification du corpus, ni migration du moteur.

## Pourquoi

Une seule source pour une préparation réutilisable : modifier la sauce une fois, requalifier tous les plats qui l'importent. Pas de copier/coller, pas de double panier, et pas de duplication des minutes de préparation d'une même instance. À distinguer d'une aide pédagogique facultative et d'une composition de plusieurs recettes au Planner (la sélection actuelle n'est pas un import culinaire).

## Cas réel existant, exact

La source de départ est [la recette propriétaire existante](https://github.com/CookiGram/cookigram/blob/35573b48e14bb79eecb74c3002720a0fcf7107b2/recipes/coeurs-de-canard-soja-gingembre-riz.gram), issue catalogue #647, non testée après cuisson selon la source. Blob `e5b9729bc6795e93c524e5ec6fb4ef0bc278d439`, SHA256 `d883085e42d0a940f2fd573c93c175db56f6168226cfb91382b3844e77461a60`, identique à la base de cette PR et à main `5e8eb76c0ed6c370e117bc3c1b3681baaca0f075` contrôlée, et main `fd708b03aa8dc47cb036dcc06325741237e75af4` lors du préflight final. Pas de fichier dans `recipes/` modifié.

- `chimichurri-coriandre-gingembre.gram` est la seule projection native du bloc « Préparer le chimichurri ». Les onze gestes, neuf occurrences d'ingrédients, le repos de 15 minutes et son arrêt observable sont conservés. Les deux notes « feuilles et tiges tendres » sortent des accolades sans modifier leur texte. Pas de soja dans cette sauce. Aucun nouveau détail de goût, de préparation, de réglage, de quantité ou de provenance.
- `coeurs-de-canard-pilote.gram` est une projection expérimentale du parent, sans copie du bloc sauce dans son corps, avec `@use "./chimichurri-coriandre-gingembre.gram" as &chimichurri` puis le vrai service `Ajouter le &chimichurri{} cru au dernier moment.` Première et unique demande, quantité non renseignée : une préparation entière telle qu'elle était utilisée dans la recette hôte. **Pas de masse, volume, nombre de portions autonomes ou rendement inventé.** Ni `{2}` (deux fournées n'est pas deux portions), ni `{100 g}`, ni fraction supposée admissible. La projection inline de comparaison est générée en mémoire/dossier jetable à partir de la source exacte, jamais versionnée.
- `module-constraints-v1.json` est une preuve et un sidecar métier strict. Host base2, scaling désactivé avec raison source (rice cooker : repère d'eau du fabricant, capacité/cuisson des cœurs non qualifiées au-delà de deux). Conserver le seuil 74 °C à cœur et les instructions existantes. Relevés par source, positions et SHA pour chaque geste, métadonnées/contrainte et correspondance service. La sous-recette n'hérite pas aveuglément d'une portion ou d'un rendement hôte. Si l'auteur valide un rendement plus tard, il faut une preuve séparée.

## Résultat compilateur (Gram 1.7.2)

Références primaires : [Modules](https://gram-lang.org/fr/docs/reference/syntax/modules/) et [Recettes modulaires](https://gram-lang.org/fr/docs/how-to/organize-modular-recipes/), niveau amont `v.1.7.2`, commit `b00cb812fced7059bdb57f46c25e78673c30a4ce`. Les observations locales priment sur les promesses documentaires. 37 appels CLI locaux, 7 retours non nuls **attendus/calibrés** (dont 2 strict host/oracle), contrôle d'intégrité et assertions sur quantité/temps/coverage/graph. Deux runs indépendants dans des dossiers neufs donnent le même evidence.json octet pour octet (SHA-256 `a5f166fc0e876c5133fcad465c645583cbba80d4375a7347b9a9ef6a2579c93b`). Le module sauce seul strict passe sans diagnostic. Les deux projections complètes ont la même alerte `INVALID_UNIT` sur l'eau « selon le repère du fabricant pour 150 g de riz » et sont refusées en strict. Ne pas supprimer l'avertissement en inventant des mL : ce n'est pas une erreur culinaire de l'original.

| Témoin réel | Inline / modulaire |
|---|---|
| Ingrédients | 25 occurrences conservées, 9 dans la sauce. Panier normalisé identique (mêmes quantités/unités/parts/occurrences ; IDs d'usage réindexés et ordre de liste différent). |
| Sauce | facteur module 1 ; aucun ingrédient fini « chimichurri » ajouté au panier. Total gingembre 4 c. à café, huile de sésame 1,5 c. à café, huile végétale 10 c. à café (1 c. café + 3 c. soupe). Pas de normalisation arbitraire de « petite gousse » : reste une ligne distincte. |
| Étapes | 5 sections / 52 gestes. Les gestes de sauce compilés sont équivalents entre oracle, module et appelant (hors IDs techniques et timings recalculés); seuls les mots du service sont référencés au lieu d'être texte simple. |
| Timers | les quatre valeurs 60,60,900,30 s sont inchangées. Le module réordonne les sections : la sauce est placée avant le riz, alors que le riz doit être lancé d'abord dans la recette source. Le repos `~{15 min}` est traité comme actif par le planificateur ; on n'en a pas déduit un marqueur passif. |
| Temps | déclaré source 35 min, métrique plan Gram inline 138,5 min et modulaire 139,5 min (+1 min collecte de préparation intermédiaire). Ce n'est pas la durée réelle, ni une correction de temps. |
| Nutrition | **aucun enrichissement ni calcul nutritionnel sur le vrai plat.** Builder public épinglé f86c6a1 avait 22/25 occurrences analysées, 88% couverture partielle : les cœurs sont non référencés, coriandre (bouquet) et petite gousse non converties. Ne pas promouvoir le total partiel. Aucune valeur CIQUAL ajoutée ou modifiée. |
| Stock amont | Avec option stock testée seulement, le module disparaît de la chronologie et son ingrédient fini affiche quantité « - », amount null, pas de grammage. Le module n'est pas présent deux fois. Pas de nutrition calculée ; aucun produit stocké supposé dans CookiGram. |

## Témoins indépendants et gardes

Toutes les données `temoin alpha/inconnu` sont **fictives**, y compris la base nutrition artificielle 100 kcal/100 g pour vérifier l'arithmétique et non conseiller une alimentation.

| Cas synthétique | Réel CLI observé |
|---|---|
| 1 binding, demandes 25 + 75 g | 100 g, une occurrence brute et un timer ; valeur artificielle100, couverture1. |
| Deux imports mêmes fichier et deux alias distincts | 200 g, deux occurrences / deux timers (même recette source, deux préparations entières distinctes) ; valeur artificielle200, couverture1. Le résumé amont `modules[]` n'expose pourtant **qu'un alias** ; ne pas s'en servir comme décompte d'instances. |
| Deux références entières au même binding sans quantité | 100 g, une préparation, aucune alerte amont. Ambigu (répartir un lot ou demander deux lots). Le garde métier whole refuse ces deux usages non quantifiés. |
| Diamant A→gauche50g/droite150g→base | 4 fichiers uniques dans garde, deux instances de base, total 200 g, 2 timers ; `modules[]` ne retient qu'un facteur de la base (1,5), mais sections révèlent 50 et 150 g : nécessité d'une identité d'instance propre à chaque chemin d'import. |
| Agrégation multi-hôtes + fichier base dans le glob | `gram shop '*.gram'` écarte par défaut la dépendance base comme entrée indépendante ; 2 recettes, 200 g. Ne pas activer `--include-modules` par défaut. |
| Mise à jour d'une source partagée | Deux hôtes entiers distincts, chacun 100 g avant. Modifier seulement le module en 110 g, recompilation donne chacun110g, chaque fois une occurrence. Aucun changement de texte hôte. |
| Scaling synthétique | sidecar base4, min2,max8,pas2 ; tests 2/8 effectifs : 50/200 g depuis100, compteur minuteur2 inchangé ; 10 et 3 refusés **avant** CLI. Sur vrai host : 4,8,10 refusés avant toute compilation (désactivé). Important : `modules[].scaleFactor` reste1 pour scale global ; ne pas en déduire la quantité. |
| Nutrition manquante | 100g connu +50g inconnu ; total connu100, couverture0,5 + MISSING_INGREDIENT. Inacceptable comme total complet malgré strict check sans DB vert. |
| Cycle / fichier manquant | strict échoue (MODULE_CYCLE, MODULE_NOT_FOUND). Le garde DFS refuse avant invocation. |
| Référence inconnue | garde structurel accepte fichiers, strict rejette UNDEFINED_REFERENCE. Ne jamais servir un build permissif incomplet. |
| Import hors racine relatif ou URL | garde refuse ; strict amont refuse MODULE_SPECIFIER_INVALID / MODULE_SCHEME_UNSUPPORTED. |
| Symlink sortant | **0 diagnostic strict amont**, témoin de fichier extérieur uniquement fictif sous scratch. Le garde refuse symlink **avant lecture**, vérifie containment et SHA, profondeur et cycles ; ne pas compiler directement dépôt non fiable. Le vrai pipeline doit staging de fichiers ordinaires approuvés et isoler le processus au niveau OS/réseau. |

Voir les détails JSON, y compris `section_instances`, preuves de vérification, retours CLI. Le garde est un sous-ensemble étroit expérimental de chemins relatifs et bindings uniques, n'implémente pas toute la syntaxe Gram, n'est pas un sandbox système, ne revendique pas sécurité générale face à des modifications concurrentes. Aucune lecture de chemin privé hors périmètre, test symlink seulement sur un fichier témoin explicitement créé. Les imports par alias de projet, déstructuration, rendement mesuré, stocks réels, variantes et cas arbitrages fractionnés nécessitent une qualification distincte.

## Décision de long terme

**GO pour auteur/diagnostic natif et pilote ciblé de modules; NO-GO pour adoption directe comme exécution Cook Mode / nutrition / publication.** L'intérêt tangible est un fichier canonique unique, deux hôtes recompilés après une modification, courses consolidées sans double compte. Le coût d'un contrat/adaptateur demeure incontournable : provenance et validation transitive des sources (digest de graphe et revalidation de tous parents), IDs stables de macro/sous-étape et d'instance par occurrence d'import, conservation de l'ordre hôte voulu et des dépendances (riz d'abord, repos), temps et timers explicitement natifs *ou* politique conservatrice, couverture nutrition fondée sur occurrences brutes uniques résolues dans le référentiel CookiGram. Ne pas réimplémenter le compilateur ou effacer une alerte native pour rendre la CI verte.

Le Core f86c6a1 actuellement épinglé et Contract 1.2.0 ne résolvent pas nativement ces imports ; le témoin discovery Core #438 indépendant montre même qu'un import manquant peut être laissé comme texte. Le Planner compose des recettes distinctes, pas des sous-recettes exécutables. Ne pas introduire `@use` dans le corpus actuel sans évolution versionnée du contrat, validation fail-closed, revue compatibilité/licence, tests #462/#463 (minuteurs, restauration, scaling, variantes), tests shopping / nutrition partial / stock, tests d'ordonnancement et revue des recettes hôtes. Aucun fork ou dépendance obligatoire embarquée : CLI séparée, pin vérifié dans un environnement isolé, sans réseau ni IA pour le calcul. Pas de sortie de draft, pin builder, recette ou pipeline changé. Éviter la double édition de deux modèles canoniques; les reçus sont générés.

### Effort
Une sauce extraite de 11 gestes avec 2 transformations purement lexicales, une référence de service dans l'hôte; deux autres changements de projection dans l'hôte (température à cœur et référence). Le coût réel dépend de la validation des hôtes après modification, pas du nombre de copies économisées seul. 37 CLI calls, aucun appel réseau de recette, aucun IA. Aucun temps humain de maintenance extrapolé. Avant migration générale : un second plat propriétaire distinct avec rendement/quantité explicitement validé + hôte variant, casser un module pour vérifier build fail-closed et invalider toutes les dépendances, comparer mêmes quantités, timers, checklist, panier et couverture au vrai UI.

## Reproduire

Outils externes provisionnés séparément (pas installés dans le catalogue) : Gram CLI/upstream packages tous exactement 1.7.2, Node24.24, Python3.12 + PyYAML. Après réinitialisation du scratch, nouvelle résolution npm `--ignore-scripts --no-audit --no-fund` ; verrou local SHA256 `dfbb9d364a3b5ead417f5cb0f08402c4d40010b313d9687467aeaa54912ed603` différent de l'ancien pilote, chacun des 10 paquets @gram-lang est resté 1.7.2. Ne pas prétendre environnement transitive byte-identique entre pilotes; contrôler empreintes avant un nouveau lot. Les fixtures et outputs ne dépendent d'aucune donnée extérieure ni d'IA, l'appel CLI reçoit HOME temporaire et environnement réduit, pas de DB externe. Pour preuve stricte isolation, exécuter dans un environnement réseau coupé (pas de promesse sandbox réseau noyau de cette exécution).

~~~sh
# E = experiments/gram-deep-integration/modules-pilot ; depuis checkout de la Draft.
# REPO, GRAM_CLI et WORK (dossier inexistant extérieur au repo) définis auparavant.
python3 "$E/module_pilot.py" --source "$REPO/recipes/coeurs-de-canard-soja-gingembre-riz.gram" \
  --gram "$GRAM_CLI" --work "$WORK"
# $WORK/evidence.json, stdout/stderr détaillés, source contrôlée SHA et blobs.
~~~

Le mode `--project` ne régénère que les trois fichiers d'expérimentation depuis source exacte; ne l'exécuter que dans une copie de travail expérimentale. Le script importe les helpers existants de l'expérience #688 (pas de moteur Core privé). Les checks négatifs attendus ne sont pas un FAIL global du pilote; un script vert n'autorise jamais la publication. Le fichier `evidence.json` ne conserve pas de chemin absolu local ou données privées.
