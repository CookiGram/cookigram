# Qualification sanitaire des recettes sous vide (#661)

Base : audit du 2026-12-04 (#661), `main` f064656. Révisé le 2026-12-05 après la
revue indépendante BLOCKED au HEAD ba33780 (D1, D2, D3 et D6). Niveau 3 de la Politique A
(`docs/foie-gras-mi-cuit-safety-dossier-2026-11-01.md`) : cette note documente le
procédé ; elle ne vaut pas autorisation de publication sans revue indépendante.

Règle appliquée : une cuisson qui ne pasteurise pas n'est retenue que si une
référence fiable désigne le danger principal et une mesure de maîtrise que la
recette impose. Servir immédiatement n'est jamais une garantie. Faute de
qualification, la recette est retirée temporairement du corpus public. Aucune
valeur n'est inventée : chaque limite ajoutée vient des références ci-dessous.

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
- **[AM]** Arrêté du 21 décembre 2009 (JORFTEXT000021573483), annexe IV, point 1,
  applicable à la restauration collective : la température à cœur d'une
  préparation ne demeure pas entre +63 °C et +10 °C pendant plus de deux heures.
  Appliquée à la maison, cette exigence professionnelle est plus stricte que
  nécessaire, ce qui la rend prudente.
- **[EHEC]** ANSES via santé.fr, « Que sont les EHEC et comment s'en prémunir ? »
  (20/08/2025) : la cuisson à cœur (70 °C) est demandée pour les viandes hachées des
  populations sensibles. Ce texte ne qualifie pas une pièce entière cuite saignante
  plusieurs heures sous vide.
- **[ANSES]** ANSES via santé.fr, « Comment garantir l'hygiène des aliments dans
  son réfrigérateur ? » (11/12/2020) : le point le plus froid du réfrigérateur est
  entre 0 et 4 °C. Cette note ne qualifie pas une trajectoire de refroidissement.

## Décisions

| # | Recette | Décision | Fondement |
|---|---|---|---|
| D1 | `faux-filet-boeuf-sous-vide` (54 °C, 1 h 30), `onglet-beurre-maitre-hotel-sous-vide` (52 °C, 2 h) | **Retirées.** La seule référence est l'exception américaine du steak intact [FC]. Elle exige une température de surface de 63 °C, impossible à vérifier à la maison, et n'a pas de portée en France. Aucune source française ne qualifie ces cuissons [EHEC] | [FC] [EHEC] |
| D2 | `roti-de-porc-sauce-echalote`, variante sous vide (60 °C, 4 h) | Corrigée : hypothèses de la table 5.1 imposées. Rôti entièrement décongelé, sorti du réfrigérateur (0 à 4 °C) juste avant, diamètre de 7 cm au plus, aucune marinade acide, sac entièrement immergé sans chevauchement dans le bain déjà à 60 °C, 4 h comptées depuis l'immersion. La table donne 4 h pour 70 mm à 60 °C ; la première version du dossier citait 225 min à tort | [B] |
| D2 | `filet-mignon-porc-miel-moutarde-thym-sous-vide` (60 °C, 90 min) | **Retirée.** 90 min ne pasteurisent qu'une épaisseur de 30 mm au plus (table 5.1). Un filet mignon entier est plus épais et son diamètre n'est pas indiqué | [B] |
| D2 | `magret-canard-sous-vide` (57 °C, 1 h 45) | **Retirée.** Le canard n'est couvert par aucune table ; on ne peut pas extrapoler depuis la volaille | [B] |
| D3 | `supreme-poulet-estragon-sous-vide` (64 °C, 75 min) | Corrigée : hypothèses de la table 4.1 imposées. Suprêmes entièrement décongelés, sortis du réfrigérateur juste avant, épaisseur de 3 cm au plus, sacs immergés sans chevauchement dans le bain déjà à 64 °C, 75 min comptées depuis l'immersion. La table donne 1 h 15 pour 30 mm à 64 °C ; aucun acide n'est mis dans le sac | [B] |
| D3 | `poulet-ail-citron-laurier-sous-vide` (74 °C, 1 h) | Corrigée : la cible existante de 74 °C à cœur est mesurée avec une sonde, et la cuisson est prolongée sinon. La mesure à cœur ne dépend pas des hypothèses des tables | Cible déjà présente dans la recette |
| D4 | `colin-beurre-citron-estragon-sous-vide` (55 °C, 30 min), `cabillaud-tomate-basilic-sous-vide` (52 °C), `saumon-confit-sous-vide` (48 °C) | **Retirées.** Ces cuissons ne pasteurisent pas (table 3.1 : 3 h 15 minimum à 55 °C pour 25 mm). La congélation maîtrise les parasites [UE], mais pas le risque bactérien. Le Food Code exige un avertissement [FC] | [B] [UE] [FC] |
| D5 | `oeuf-parfait-64c-creme-champignons`, `oeufs-parfaits-creme-champignons-noisettes-sous-vide` (63–64 °C, 45 min) | **Retirées.** Œuf non pasteurisé ; aucune mesure de maîtrise n'est publiée [B] [FC] | [B] [FC] |
| D6 | `creme-brulee-vanille-sous-vide`, `cheesecake-individuel-citron-sous-vide` | Corrigées : refroidissement qualifié par un critère mesuré. Pots plongés dès la sortie du bain dans l'eau glacée ; le cœur, mesuré à la sonde, doit descendre sous 10 °C en 2 h au plus, sinon la préparation n'est pas consommée ; puis réfrigération entre 0 et 4 °C. Aucune durée de conservation n'est ajoutée, faute de source domestique | [AM] [ANSES] |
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
