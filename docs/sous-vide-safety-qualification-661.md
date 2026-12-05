# Qualification sanitaire des recettes sous vide (#661)

Base : audit du 2026-12-04 (#661), `main` f064656. Niveau 3 de la Politique A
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
  5.1 (viande : bœuf, porc, agneau) donnent des temps qui incluent la montée en
  température, pour un aliment décongelé partant de 5 °C. Elles sont reprises dans
  `cookigram-core` `generator/sous_vide.py`. Les tables ne couvrent pas le magret.
  Baldwin réserve le poisson non pasteurisé aux personnes non immunodéprimées et
  recommande de congeler le poisson mi-cuit contre les parasites. Le seul œuf qu'il
  donne comme pasteurisé est cuit à 57 °C pendant au moins 1 h 15.
- **[FC]** FDA Food Code 2022, 3-401.11(C)(2), via la fiche FDA *Intact Steak
  Decision-Tree*. Un steak de bœuf entier et intact peut être servi saignant s'il
  est saisi en surface : les pathogènes ne sont présents qu'en surface. N'est pas
  intact un steak attendri mécaniquement, injecté de saumure ou reconstitué. Le
  poisson et l'œuf peu cuits ne bénéficient pas de cette dérogation : ils exigent
  un avertissement au consommateur.
- **[UE]** Règlement (CE) 853/2004, annexe III, section VIII, chapitre III, partie
  D, modifié par le règlement (UE) 1276/2011. Les produits de la pêche consommés
  crus ou presque crus doivent être congelés (−20 °C pendant 24 h, ou −35 °C
  pendant 15 h). Cette obligation vise les professionnels ; elle ne qualifie pas le
  risque bactérien.
- **[ANSES]** ANSES via santé.fr, « Comment garantir l'hygiène des aliments dans
  son réfrigérateur ? » (11/12/2020) : réfrigérer dans les 2 heures au plus, le
  point le plus froid du réfrigérateur étant entre 0 et 4 °C.

## Décisions

| # | Recette | Décision | Fondement |
|---|---|---|---|
| D1 | `faux-filet-boeuf-sous-vide` (54 °C, 1 h 30, 3 cm) | Corrigée : pièce intacte exigée, toutes les faces saisies, suppression du maintien de 3 h dans le bain (non pasteurisé) | [FC] |
| D1 | `onglet-beurre-maitre-hotel-sous-vide` (52 °C, 2 h) | Corrigée : pièce intacte exigée, toutes les faces saisies | [FC] |
| D2 | `roti-de-porc-sauce-echalote`, variante sous vide (60 °C, 4 h) | Corrigée : diamètre de 7 cm au plus (table 5.1, 70 mm à 60 °C = 225 min ≤ 240 min) | [B] |
| D2 | `filet-mignon-porc-miel-moutarde-thym-sous-vide` (60 °C, 90 min) | **Retirée.** 90 min ne pasteurisent qu'une épaisseur de 30 mm au plus (table 5.1). Un filet mignon entier est plus épais et son diamètre n'est pas indiqué | [B] |
| D2 | `magret-canard-sous-vide` (57 °C, 1 h 45) | **Retirée.** Le canard n'est couvert par aucune table ; on ne peut pas extrapoler depuis la volaille | [B] |
| D3 | `supreme-poulet-estragon-sous-vide` (64 °C, 75 min) | Corrigée : épaisseur de 3 cm au plus (table 4.1, 30 mm à 64 °C = 75 min) ; l'affirmation « pasteurise totalement » devient conditionnelle | [B] |
| D3 | `poulet-ail-citron-laurier-sous-vide` (74 °C, 1 h) | Corrigée : la cible existante de 74 °C à cœur est mesurée avec une sonde, et la cuisson est prolongée sinon | Cible déjà présente dans la recette |
| D4 | `colin-beurre-citron-estragon-sous-vide` (55 °C, 30 min), `cabillaud-tomate-basilic-sous-vide` (52 °C), `saumon-confit-sous-vide` (48 °C) | **Retirées.** Ces cuissons ne pasteurisent pas (table 3.1 : 3 h 15 minimum à 55 °C pour 25 mm). La congélation maîtrise les parasites [UE], mais pas le risque bactérien. Le Food Code exige un avertissement [FC] | [B] [UE] [FC] |
| D5 | `oeuf-parfait-64c-creme-champignons`, `oeufs-parfaits-creme-champignons-noisettes-sous-vide` (63–64 °C, 45 min) | **Retirées.** Œuf non pasteurisé ; aucune mesure de maîtrise n'est publiée [B] [FC] | [B] [FC] |
| D6 | `creme-brulee-vanille-sous-vide`, `cheesecake-individuel-citron-sous-vide` | Corrigées : 2 h au plus hors du réfrigérateur, puis réfrigération entre 0 et 4 °C. Aucune durée de conservation n'est ajoutée, faute de source | [ANSES] |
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
