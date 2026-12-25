# Adding a new appliance (equipment contract v2)

Parent issue: https://github.com/CookiGram/cookigram/issues/495.
BBQ extension: https://github.com/CookiGram/cookigram/issues/520.
Canonical contract: `docs/equipment-contract-495.md`.
Corpus audit: `docs/equipment-audit-495.md`.

## 1. Key naming

- `snake_case`, English, singular family noun: `air_fryer`, `stand_mixer`,
  `rice_cooker`, `pizza_oven`, `pressure_cooker`.
- BBQ families added by #520 are `barbecue` (`charcoal_kettle` or `gas_grill`)
  and `plancha` (`standard`). Do not make fuel, accessories, brands, or kettle
  sizes into appliance keys.
- One key per device **family**, not per brand or size. Brands, sizes, and
  model variants go in the **values** list (`pizza_oven: [ooni, koda, …]`,
  `pressure_cooker: [instant_pot, cookeo]`), never in the key.
- #681 adds `ice_cream_maker` as one family. Use the exact
  capability `ninja_swirl_nc701eu`, not a brand key or unsupported model alias.
- Utensils (casserole, poêle, fouet, spatule, … — full list in contract §8)
  must never become keys; they stay in `required_equipment`.

## 2. Values

- Default value is `[standard]` — the generic device of the family. Use it
  unless models genuinely change matching (pizza brand models, Thermomix TM
  list, `four` heat modes, pressure-cooker capabilities).
- Canonical stored values are lowercase; parsers normalize case on read
  (`Cookeo` → `cookeo`).
- If the new device is a model/capability of an existing family (a new
  multicooker brand, a new pizza-oven make), add a **value** to the existing
  key — do not create a key.
- Capability families match explicitly named values: `barbecue: [charcoal_kettle]`
  does not match `barbecue: [gas_grill]`. A generic legacy boolean profile is
  wildcard-compatible; new profiles should select explicit capabilities.
- Ice cream makers distinguish `[standard]` and `[ninja_swirl_nc701eu]`.
  Generic/other-model ownership never satisfies the specific requirement.
  Reject unknown/malformed requirement values rather than using a generic
  fallback; see contract §3.2. Do not infer support from the CREAMi name.
- Sous-vide recipes may use `[standard]` when any circulator works. Keep
  `anova_precision_cooker` only when the recipe genuinely depends on that
  named capability. Legacy boolean sous-vide profiles preserve their old
  family-wide behavior.
- Combustibles are declared separately as `fuel_requirements`, for example
  `charcoal: [briquettes]` or `smoking_wood: [oak]`. They are not ingredients
  or appliances. Standard optional utensils/accessories stay in
  `required_equipment` and remain non-blocking.

## 3. Label rule

- Primary UI label is generic French with **no brands**: Air Fryer, Robot
  pâtissier, Rice cooker, Four à pizza, Autocuiseur / Multicuiseur, Blender,
  Mixeur plongeant, Robot multifonction, Micro-ondes, Mijoteuse, Barbecue,
  Plancha, Machine à glaces.
- Brands/models appear only in secondary refinements, tooltips, or variant
  names. Add the label to the `UI_LABELS` table in
  `tests/test_equipment_model_495.py` and to the contract §1 table.

## 4. Tests to extend

When adding a key (or a value with matching semantics), extend
`tests/test_equipment_model_495.py`:

1. parsing: the new key in inline and (if used) block-list syntax;
2. normalization/matching: any alias or value mapping, with the
   both-directions cases (match + block);
3. disjunction, if the device is an either/or alternative to another key
   (like `blender` / `immersion_blender` — OR, never AND);
4. the `UILabelTests` brand-token check automatically covers the new label —
   keep it green.

## 5. Core shape constraint

`cookigram-core` validates `appliances` as a dict of key → **list of model
strings** (`generator/schema.py` §8) with no key allowlist. A valid shape
alone does not qualify a new family/model for runtime filtering. Put new
family matching, profile refinements, labels and icons in Core, and qualify
the exact builder before admission. The #681 Core support is proposed in
[Core #466](https://github.com/CookiGram/cookigram-core/pull/466); the old
pinned builder does not expose the ice cream maker. The actual generated
preferences panel includes families declared by admitted recipes/variants,
not this reference document or the historical prototype. Do not change
the pin or admit unqualified recipes merely to show a profile option.
