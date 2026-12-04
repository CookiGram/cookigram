---
name: culinary-review
description: Independent pre-publication culinary and food-safety review of a CookiGram `.gram` recipe by a fresh-context agent. Use before publishing a new or heavily edited recipe; do not use to rewrite or import recipes.
---

# Independent culinary review

Run as a reviewer with fresh context: do not reuse the author's reasoning, only
the recipe, its source and its image. Read the full `.gram` file, `AGENTS.md`,
the source URL if any, the final image and `image-prompts/<slug>.md`.
Do not invent data. Missing data is a finding, never "safe".

## Checks

1. Ingredients vs steps: every `@ingredient` used in a step is listed, every
   listed ingredient is used, quantities split across steps add up to the
   total, no empty `@x{}` for an ingredient that is never quantified.
2. Order and gaps: steps are in cookable order (preheat, rest, cool before
   fill, drain before blend); no missing step (peel, rinse, drain, chill, rest);
   each cooking step has an observable stop state; `prep_time` / `total_time`
   cover the sum of timers and passive times.
3. Appliance settings: oven, air fryer, Thermomix speed/time/temperature and
   sous-vide bath are plausible for the food and quantity. The TM31 reaches
   120 °C only as Varoma: in a TM31-compatible recipe that setting should read
   `^{Varoma}`, not a programmable 120 °C (FIX, never auto-reject). Any TM31 or
   other compatibility claim needs a source or an owner test (OWNER).
4. Food safety (state what is verified and what is not):
   - Core temperature for poultry, minced meat, pork, fish, eggs; sous-vide
     bath temperature + time + thickness against the Baldwin tables in
     `cookigram-core` `generator/sous_vide.py` (beef/poultry 55-66 C, lean fish
     55-60 C, thawed, 5 C start). Outside these tables (other species, below
     55 C, above 66 C, eggs) the tables do not apply: say so, do not extrapolate.
   - Raw or lightly cooked egg, raw fish, or low-temperature service.
   - Jars, canning, oil/garlic/herb infusions, vacuum-packed storage (botulism).
   - Cooling and storage: rapid cooling, fridge time, reheating, shelf life
     only if sourced.
   - Allergen wording: no "allergen-free" claim; undeclared allergens in
     ingredients (gluten, egg, milk, nuts, fish, soy, sesame, mustard, celery).
5. Recipe vs illustration: the image shows the ingredients, vessel, cut and
   doneness the recipe describes, nothing it does not support (garnish,
   brand, appliance). Mismatch = FIX on the image or the recipe.

## Escalate to the owner (never decide alone)

- Food-safety situations beyond the tables above (long cook below 54.4 C,
  eggs, chill-and-store, jars, oil infusions).
- Claims that the recipe was tested by a human or "validated".
- Allergen or dietary-suitability claims.
- Appliance compatibility with no source.

## Output

```
Verdict: PASS | FIX | OWNER
- [FIX] <where>: <problem> -> <minimal correction>
- [OWNER] <where>: <question, with the data that is missing>
- Checked and OK: <short list>
- Not checked: <what could not be verified and why>
```

PASS only if no FIX or OWNER item remains. Report only; do not edit the recipe.
