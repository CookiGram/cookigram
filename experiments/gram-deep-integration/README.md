# Expérimentation : CookiGram en Gram natif 1.7.2

**État : comparaison locale, non activable.** À lire avec l'expérience moteur distincte [Core #471](https://github.com/CookiGram/cookigram-core/pull/471). Ni la branche principale, ni les recettes publiables, ni le pin builder, ni la garde de publication, ni les données ingrédients/nutrition ne sont modifiés.

## Décision proposée

**GO pour une deuxième expérience ciblée de diagnostics et de contrat sémantique ; NO-GO pour réécrire en masse ou publier avec Gram comme moteur de référence à ce stade.** Gram impose une syntaxe plus explicite et détecte certains cas ambigus utiles. Ses structures typées ne garantissent pas la sémantique du Mode Cuisiner, des listes de courses, du planner ni la capacité des appareils. L'intérêt durable se mesure par les défauts réellement évités et le coût de maintenance, pas le taux de parsing seul.

## Échantillon et traçabilité

12 fiches distinctes, 14 méthodes (deux basquaises et deux mayonnaises), à la révision source publique `35573b48e14bb79eecb74c3002720a0fcf7107b2` et au builder public Core `f86c6a197cb1450dcd26f971e67475ff33b476ce`. Chaque fichier de `native/` est une projection d'une méthode existante, pas une recette nouvellement validée.

| Fiche | Cas éprouvé |
|---|---|
| Poulet aux lentilles / moutarde | Familial, portions 2–8, durée fourchette, quantité indicative, note de masse par pièce |
| Rôti de porc / échalote | Thermomix Varoma, méthode déclarée, température à cœur, scaling désactivé |
| Poulet basquaise | Variantes cocotte / Thermomix, remplacements, quantité pièces + masse |
| Sauce mayonnaise | Deux méthodes, insertions/remplacements/équipement, incrément de portions de 2 |
| Risotto champignons | Thermomix/Varoma, contraintes appareils et scaling désactivé |
| Ailes croustillantes | Air fryer, durée et bornes historiques |
| Sheet pan poulet / citron | Four, huile répartie, quantités et notes |
| Pulled pork fumé | BBQ, quantités composées, durée cuisson non inventée |
| Croquettes de poissons | Thermomix/poêle, bornes absentes |
| Overnight oats | Repos long, garniture facultative, bocal et portions 1–4 |
| Salade de lentilles | Geste parallèle explicite |
| Sauce bolognaise rapide | Aides « pourquoi/comment » opt-in #541 |

`manifest.json` et `receipts/` conservent le chemin, blob Git et SHA-256 originaux, auteur/source/métadonnées, positions des actions et sous-étapes, provenance des patches de variante, jetons de quantité et transformations, empreintes des fichiers natifs, règles de portions/appareils, aides existantes et limites. Ces reçus sont des preuves, pas un format cible à long terme. Les textes sources originaux ne sont pas redoublés : récupération octet-identique depuis Git (12/12) ; **aucun inverse à partir du JSON Gram compilé**.

Le convertisseur expérimental `pilot.py` sépare les 12 fichiers par méthode et matérialise les patches déjà déclarés ; actions `##`, gestes en paragraphes, annotations explicites. Une fourchette française `20 à 25 min` devient `20-25 min`, une note de préparation non ambiguë sort des accolades, un facultatif explicite devient `@?`, un qualificatif de température sort en note. Les quantités composées, doubles dimensions, liquides « un filet », Varoma, valeurs et instructions existantes sont conservés sans deviner une conversion. La concurrence reste un ID/texte dans le reçu, **pas** un graphe d'ordonnancement natif équivalent. Aucune durée active/passive n'a été inventée.

## Résultats mesurés (et ce qu'ils ne prouvent pas)

`evidence.json` contient les résultats détaillés, les diagnostics et des exemples localisés. Comparaison oracle : lecture de la recette exacte par le parseur du **builder public épinglé**, puis quantités, noms, ordre, températures, timers et corps natifs compilés ; unités comparées seulement si une identité métrique ou une conversion de cuillères non ambigüe est explicitée. Pas de comparaison nutritionnelle.

| Mesure | Avant / après / diagnostic |
|---|---|
| Vérificateur Gram natif strict, sans DB | 12/12 fichiers sources rejetés par le parseur amont (12 erreurs de dialecte, pas 12 erreurs culinaires). Projection : 12/14 méthodes acceptées et compilées sans avertissement ; 2 rejetées. |
| Structure | 60 IDs d'action et 238 sous-étapes alignés avec l'oracle Core dans les reçus de 14 méthodes ; 54 sections et 216 paragraphes contrôlés dans les 12 natifs compilés. |
| Ingrédients et équipements | 130 occurrences d'ingrédients, 26 d'équipement alignées ; 113/115 quantités nominales comparables égales, 2 divergentes ; 5 unités et 10 quantités non chiffrées incomparables. |
| Précision | 5 fourchettes ingrédients conservent les bornes, 40 notes extraites exactes, 6 facultatifs explicitement typés. |
| Timers | 31/33 valeurs nominales égales ; 2 fourchettes gardent leurs bornes, mais le nominal Gram et le compte à rebours Core diffèrent. |
| Température | 14 valeurs numériques égales, 5 littéraux préservés (Varoma) sans contrainte physique prouvée. |
| Métadonnées essentielles | 108 valeurs plates et 3 contextes méthodes exacts ; 1 ID de parallélisme en reçu seulement. « Même valeur plate » ≠ mêmes fonctions du catalogue. |
| Planning | 12/12 durées totales calculées Gram différentes de la durée déclarée CookiGram. Aucun temps de cuisson mesuré. |
| Portions | Poulet-lentilles : 2→8 portions, lentilles 150→600 g et timers inchangés. **10 portions acceptées à tort vis-à-vis de la borne métier 8** ; rôti Varoma avec scaling désactivé pourtant compilé à 8. |
| Publication existante | Garde, Contract, lint public, audit images, build et surfaces générées passent ; 280 recettes, résultat `recipes.json` identique octet pour octet au snapshot publié ; aucun fichier expérimental produit dans le site. |

### Exemples qui changent la conclusion

- **Refus utile :** les deux méthodes du poulet basquaise conservent `4 pièces, 800 g, coupées en hauts de cuisse et pilons`. Gram refuse. Réduire arbitrairement à « 800 g » ou « 4 pièces » ferait disparaître une dimension. Il faut un champ de masse de référence (total/indicatif) en plus des unités comptées et une règle de scaling validée, ou maintenir cette fiche hors migration.
- **Quantité composée :** deux jetons du pulled pork `1 c. à soupe + 1 3/4 c. à café`. Core expose le nominal 1 c. à soupe ; Gram expose 4,75 c. à café avec les composantes. C'est un écart intéressant à reproduire dans le panier et la nutrition ; ce test ne prouve pas une erreur finale de liste de courses ni une vérité de la conversion nutritionnelle.
- **Double unité par pièce :** 5 filets, environ 160 g chacun. Le diagnostic local Core expose 160 g, Gram 5 pièces avec note. Ni masse totale ni rapport pièce/masse nutritionnel ne doivent être déduits silencieusement. Même prudence pour le jus et le zeste d'un citron et les unités libres/qualificatives.
- **Temps :** 20–25 et 7–10 min dans poulet-lentilles. Gram conserve les endpoints et donne 22,5 / 8,5 min en nominal ; son ordonnanceur donne 25 / 10 min (Core 1500/600 secondes). Un futur adaptateur doit conserver les bornes **et** une politique explicite de compte à rebours. La durée déclarée familiale est 65 min ; les métriques Gram donnent 92 min (ordonnanceur 96).
- **Appareils et planning :** rôti Varoma 75 → 118,08 min, mayonnaise Thermomix 10 → 35 min, mayonnaise mixeur 5 → 36 min, BBQ 1 340 → 783 min. Ces différences sont les heuristiques (par ex. préparation et temps par paragraphe) et des choix de modèle, pas des corrections de temps réel. Pas de scaling automatique d'un récipient TM31 ni d'une température/pression.
- **Aides :** l'aide opt-in #541 du bolognaise reste référencée par empreinte source et IDs de macro (faire revenir / mijoter la sauce). Elle n'est ni injectée dans les instructions chef, ni activée par le test. Aucune promesse de conservation à l'exécution sans test UI.

## Rigueur, effort et coût d'entretien

L'amont impose un modèle utile : quantités typées (fourchettes, fractions, sommes, facultatifs) et diagnostics de syntaxe plus précis. Il rend certaines ambiguïtés **visibles**, mais le modèle de parsing plus strict ne suffit pas à vérifier les choix culinaires. Douze méthodes compilent sans avertissement malgré des divergences de portions/durées et de quantité. Un adaptateur qui normalise une double dimension ou invente un temps pour rendre le checker vert masque une erreur au lieu de l'éliminer.

- 42 548 octets de sources → 29 989 octets de natif (14 méthodes), 49 transformations lexicales tracées. Les 12 reçus et index occupent 271 597 octets, environ **6,38×** les sources ; natif + reçus/index ~7,09× les sources. Ce coût est acceptable pour un pilote d'audit, non comme obligation d'écriture d'une recette ordinaire.
- Projection déterministe, 12 sources récupérées bit à bit, 14 empreintes natives vérifiées ; tamper test négatif. Un second build identique du poulet-lentilles produit exactement les mêmes octets (pas une preuve de déterminisme inter-OS ni de tout le corpus). 12 sorties natives compilées = 180 968 octets, non commises.
- Temps local observé, non benchmark : vérification 12 sources ~0,96 s ; 14 méthodes ~0,98 s ; strict ~0,87 s ; compilation 12 ~1,04 s (hors installation). Le temps humain d'édition/revue par fiche n'a **pas** été mesuré. Mesurer ce temps avant d'estimer 280 recettes.
- Le texte natif est plutôt agréable à lire et les gestes simples restent courts. Les variantes deviennent plusieurs fichiers et peuvent diverger en édition. Les conventions Core sur IDs, patches, parallélisme, appareils et bornes nécessitent un contrat ou sidecar compact. Ne pas obliger les auteurs à maintenir manuellement deux versions et des centaines de lignes de reçus.
- Une base ingrédients/import acceptée par un schéma ne garantit pas la préservation des champs spécifiques CookiGram (masse par pièce, densité, conversions, fond de placard). L'expérience ne branche aucun référentiel ni nutrition automatique ; aucun calcul de pression/sûreté/conservation n'est qualifié.

### Étape suivante, avant d'autoriser une réécriture complète

1. Définir les règles métier canoniques : IDs inchangés, surcharges de variante, snapshot source/provenance, quantités doubles et notes, portions min/max/pas/désactivation, temps et fourchettes, ordre/concurrence, réglages et limites appareil, aides optionnelles.
2. Choisir la forme d'auteur (extensions natives validées ou petit sidecar strict) pour éviter deux sources de vérité. Les reçus d'audit peuvent être générés ; seuls les champs métier non exprimables doivent rester éditables.
3. Fixtures golden pour chaque exemple ci-dessus, avec erreurs négatives obligatoires : perte de dimension, ID déplacé, aide obsolète, concurrence perdue, scaling hors bornes, durée/fraction différente et mauvaise capacité machine. Ne pas auto-corriger pour rendre le build vert.
4. Mettre à l'épreuve le contrat et le vrai consommateur : Cuisiner (mêmes gestes, variantes, timers et quantités), courses (composées, unités et quantités qualitatives, sans inventer nutrition), Planner (même temps publié et limites portions). Revue culinaire indépendante et tests navigateurs sur un petit échantillon avant décision. Aucun résultat de cette PR n'autorise ces opérations.
5. Mesurer durée d'auteur/revue, erreurs détectées avant/après, bruit des diagnostics, coût du pin + mise à niveau et taille du sidecar ; convertir par lots uniquement si ces mesures justifient le bénéfice. À chaque source qu'on ne peut représenter exactement, refuser et conserver la fiche faite pour CookiGram. Si l'adaptateur doit réimplémenter la majorité du moteur, garder Gram comme linter/diagnostic optionnel.

## Reproduire (outils explicitement provisionnés, pas installés dans le catalogue)

Le dépôt catalogue autonome n'a pas le moteur ni ses outils de tests. Les commandes suivantes concernent **uniquement ce pilote**, avec dépendances externes publiques préinstallées dans un environnement isolé. Pour l'oracle, vérifier les deux artefacts SHA-256 de `.builder.json` et utiliser les roues du builder public correspondant. Gram CLI upstream 1.7.2, tag `v.1.7.2`, commit `b00cb812fced7059bdb57f46c25e78673c30a4ce`; qualification avec toutes les dépendances `@gram-lang/*` fixées à 1.7.2 (lock SHA-256 `a363890a4c6cad9cd7d59a613d78341b0434fee2637cdd07d1db1bf71b7ec805`). PyYAML requis. Reconstituer/contrôler le lock et le binaire avant une nouvelle qualification ; le lock local n'est pas ajouté au dépôt. Aucune dépendance Gram liée au code catalogue ni redistribution d'amont ; les sorties dérivent des sources CookiGram, pas de sources externes recopiées. `qualify.py` utilise une HOME/cache jetables, `CI=1`, `GRAM_NO_UPDATE_CHECK=1`, commandes locales uniquement : `check --skip-db --format json`, `build --skip-db --no-mass-standardization --no-yield-calculation --no-nutrition-estimation`. Aucun appel IA. Pour preuve stricte d'isolation, lancer dans un environnement réseau coupé (pas de promesse d'isolement réseau noyau dans cette exécution).

Depuis le checkout de cette branche, définir `REPO`, `E="$REPO/experiments/gram-deep-integration"`, `WORK` (nouveau répertoire hors dépôt), `GRAM_CLI` (chemin absolu vers l'exécutable contrôlé). Puis :

~~~sh
python3 "$E/pilot.py" verify --repo "$REPO" --directory "$E"
(cd "$E" && python3 -m unittest -q test_pilot.py)
python3 "$E/qualify.py" --repo "$REPO" --pilot-dir "$E" --gram-cli "$GRAM_CLI" --work-dir "$WORK"
# Avec PYTHONPATH ou venv isolé contenant exclusivement les roues publiques vérifiées :
python3 "$E/compare.py" --repo "$REPO" --pilot-dir "$E" --work-dir "$WORK"
~~~

Pour régénérer et comparer les fichiers de projection, utiliser `pilot.py project --repo "$REPO" --directory "$NOUVEAU_DOSSIER"` hors du catalogue puis vérifier par diff et empreintes. Ne pas interpréter le succès du script de comparaison comme validation générale : le rapport constate différences et refus.

Les contrôles catalogue exécutés en plus : `scripts/check-publication-exclusions.py`, Contract 1.2.0, linter public et audit images, build du site par le builder public f86c6a1, contrôle des surfaces générées. Leur succès prouve l'isolement de l'expérience, pas la qualité du nouveau dialecte. Pas de navigateur sur du natif, pas de test utilisateur ni de cuisine physique, ni connexion Core privé, déploiement ou variation de pin.
