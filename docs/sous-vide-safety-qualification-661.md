# Qualification sanitaire des recettes sous vide (#661)

Base : audit du 2026-12-04 (#661), `main` f064656. Révisé le 2026-12-05 après la
revue indépendante BLOCKED au HEAD ba33780 (D1, D2, D3 et D6), puis les décisions
du propriétaire de privilégier les méthodes domestiques conventionnelles pour D2/D3
et de retirer provisoirement les deux desserts D6. La qualification suit désormais
la Politique A (`docs/foie-gras-mi-cuit-safety-dossier-2026-11-01.md`) selon le
procédé et son usage : cuisson servie immédiatement ou conservation après cuisson.

Règle appliquée : qualifier la méthode et le résultat réellement annoncés. Pour
une cuisson domestique servie immédiatement, privilégier une température à cœur
issue d'une recommandation domestique pour l'aliment concerné ou une table
culinaire qui couvre précisément le procédé. Distinguer cette cuisson de la
conservation après cuisson, qui demande une maîtrise documentée du refroidissement
et du stockage. Si la recette ne dispose d'aucune méthode suffisante, ne retirer
que la variante ou la recette concernée, sans extrapoler de durée.

## Références

- **[B]** D. Baldwin, *A Practical Guide to Sous Vide Cooking*
  (douglasbaldwin.com/sous-vide.html). Les tables 3.1 (poisson), 4.1 (volaille) et
  5.1 (viande : bœuf, porc, agneau) valent pour un aliment décongelé « starting at
  41°F / 5°C and put in a […] water bath » : la montée en température depuis 5 °C
  est comprise dans les temps, comptés depuis l'immersion dans un bain déjà à la
  température. Les sachets doivent être entièrement immergés et ne pas se
  chevaucher. Une marinade acide dans le sac peut doubler les temps (Listeria). Les
  tables ne couvrent pas le magret.
  Baldwin réserve le poisson non pasteurisé aux personnes non immunodéprimées et
  recommande de congeler le poisson mi-cuit contre les parasites. Le seul œuf qu'il
  donne comme pasteurisé est cuit à 57 °C pendant au moins 1 h 15.
- **[FC]** FDA Food Code 2022, 3-401.11(C)(2), via la fiche FDA *Intact Steak
  Decision-Tree*. Un steak de bœuf entier et intact peut être servi saignant s'il
  est saisi en surface : les pathogènes ne sont présents qu'en surface. Conditions
  complètes : pièce intacte, cuite dessus et dessous jusqu'à une température de
  surface de 63 °C (145 °F), avec changement de couleur sur toutes les faces
  extérieures, et servie dans un établissement. N'est pas intact un steak attendri
  mécaniquement, injecté de saumure ou reconstitué. C'est un code modèle pour les
  établissements américains : il n'a pas de portée en France ni pour une recette
  domestique. Le
  poisson et l'œuf peu cuits ne bénéficient pas de cette dérogation : ils exigent
  un avertissement au consommateur.
- **[UE]** Règlement (CE) 853/2004, annexe III, section VIII, chapitre III, partie
  D, modifié par le règlement (UE) 1276/2011. Les produits de la pêche consommés
  crus ou presque crus doivent être congelés (−20 °C pendant 24 h, ou −35 °C
  pendant 15 h). Cette obligation vise les professionnels ; elle ne qualifie pas le
  risque bactérien.
- **[EHEC]** ANSES via santé.fr, « Que sont les EHEC et comment s'en prémunir ? »
  (20/08/2025) : la cuisson à cœur (70 °C) est demandée pour les viandes hachées des
  populations sensibles. Ce texte ne qualifie pas une pièce entière cuite saignante
  plusieurs heures sous vide.
- **[ANSES]** ANSES, « Conseils d'hygiène dans la cuisine » : maintenir la zone la
  plus froide du réfrigérateur à 4 °C, ne pas dépasser deux heures à température
  ambiante avant réfrigération et consommer les restes en moins de trois jours.
  Ces conseils généraux ne qualifient pas une conservation sous vide après cuisson
  (https://www.anses.fr/fr/article/conseils-dhygiene-cuisine-dix-gestes-simples-prevenir-risques-microbiologiques).
- **[HC]** Santé Canada, *Safe internal cooking temperatures* : les pièces et rôtis
  de porc doivent atteindre 71 °C; les morceaux de poulet 74 °C. Mesurer la partie
  la plus épaisse et poursuivre la cuisson si la température n’est pas atteinte
  (https://www.canada.ca/en/health-canada/services/general-food-safety-tips/safe-internal-cooking-temperatures.html).

## Décisions

| # | Recette | Décision | Fondement |
|---|---|---|---|
| D1 | `faux-filet-boeuf-sous-vide` (54 °C, 1 h 30), `onglet-beurre-maitre-hotel-sous-vide` (52 °C, 2 h) | **Retirées.** La seule référence est l'exception américaine du steak intact [FC]. Elle exige une température de surface de 63 °C, impossible à vérifier à la maison, et n'a pas de portée en France. Aucune source française ne qualifie ces cuissons [EHEC] | [FC] [EHEC] |
| D2 | `roti-de-porc-sauce-echalote` | Variante sous vide retirée. La méthode Varoma conventionnelle reste seule : mesurer le cœur et poursuivre jusqu’à 71 °C selon Santé Canada. | [HC] |
| D2 | `filet-mignon-porc-miel-moutarde-thym-sous-vide` (60 °C, 90 min) | **Retirée.** 90 min ne pasteurisent qu'une épaisseur de 30 mm au plus (table 5.1). Un filet mignon entier est plus épais et son diamètre n'est pas indiqué | [B] |
| D2 | `magret-canard-sous-vide` (57 °C, 1 h 45) | **Retirée.** Le canard n'est couvert par aucune table ; on ne peut pas extrapoler depuis la volaille | [B] |
| D3 | `supreme-poulet-estragon-sous-vide` | Variante sous vide retirée. La méthode traditionnelle à la poêle reste seule : mesurer chaque suprême dans sa partie la plus épaisse et poursuivre jusqu’à 74 °C selon Santé Canada. | [HC] |
| D3 | `poulet-ail-citron-laurier-sous-vide` (74 °C, 1 h) | Corrigée : la cible existante de 74 °C à cœur est mesurée avec une sonde, et la cuisson est prolongée sinon. La mesure à cœur ne dépend pas des hypothèses des tables | Cible déjà présente dans la recette |
| D4 | `colin-beurre-citron-estragon-sous-vide` (55 °C, 30 min), `cabillaud-tomate-basilic-sous-vide` (52 °C), `saumon-confit-sous-vide` (48 °C) | **Retirées.** Ces cuissons ne pasteurisent pas (table 3.1 : 3 h 15 minimum à 55 °C pour 25 mm). La congélation maîtrise les parasites [UE], mais pas le risque bactérien. Le Food Code exige un avertissement [FC] | [B] [UE] [FC] |
| D5 | `oeuf-parfait-64c-creme-champignons`, `oeufs-parfaits-creme-champignons-noisettes-sous-vide` (63–64 °C, 45 min) | **Retirées.** Œuf non pasteurisé ; aucune mesure de maîtrise n'est publiée [B] [FC] | [B] [FC] |
| D6 | `creme-brulee-vanille-sous-vide`, `cheesecake-individuel-citron-sous-vide` | Retirées temporairement du catalogue public : aucune méthode conventionnelle autonome n’est disponible dans le corpus et la consigne de refroidissement ne documente pas une vérification représentative de tous les pots. Une éventuelle réintégration exige une méthode domestique sourcée couvrant le refroidissement de tous les contenants; aucune durée de conservation n’est extrapolée. | [ANSES] [B] |
| D7 | paleron (80 °C, 12 h), poitrine de porc (74 °C, 8 h), souris d'agneau (68 °C, 24 h) | Confirmée sans action : cuissons longues au-dessus de la plage des tables, sans prétention de pasteurisation limite | [B] |
| D8 | asperges, betteraves, carottes, grenailles, poires | Confirmée sans action sanitaire | — |

## Remise en publication d'une recette retirée

Les fichiers restent dans l'historique Git ; on les restaure depuis le commit
parent du retrait. Une recette revient seulement avec une mesure de maîtrise
sourcée et une revue indépendante (`.agents/skills/culinary-review/SKILL.md`),
suivies de la mise à jour du manifeste approuvé selon la Politique A. Pistes :
- **Porc** : épaisseur mesurée et temps de la table 5.1.
- **Poisson** : temps de pasteurisation de la table 3.1.
- **Œufs** : œufs pasteurisés, ou 57 °C pendant au moins 1 h 15 [B].
- **Magret** : référence propre au canard.
- **Faux-filet, onglet** : référence française pour une pièce entière cuite
  saignante sous vide, ou température de bain et durée tirées de la table 5.1. Le
  faux-filet a aussi une variante à la poêle, qui pourrait revenir seule : c'est
  une décision culinaire de l'owner.
