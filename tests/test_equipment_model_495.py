"""Contract tests for CookiGram/cookigram#495 (Lane B — contract/model).

Reference implementation of the canonical equipment contract v2 defined in
``docs/equipment-contract-495.md`` plus corpus tests pinning the
``origin/main`` recipe vocabulary. Lane B edits no recipes and no prototype
files: the contract lives here (tests) and in the docs.

Covers (per issue §5 + Lane B brief):
- parsing of new keys;
- retrocompat of all existing keys on the origin/main corpus;
- four/oven alias;
- pizza generic-vs-model matching;
- blender vs immersion_blender disjunction (either/or, no false block);
- pressure-cooker normalization incl. brand-cased Cookeo;
- standard-utensil recipes never blocked;
- no-brand UI-label rule (generic French labels).
"""

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]
RECIPES = ROOT / "recipes"

# --- Canonical contract (§1, §7 of docs/equipment-contract-495.md) ---

CANONICAL_KEYS = frozenset({
    "air_fryer",
    "stand_mixer",
    "rice_cooker",
    "pizza_oven",
    "pressure_cooker",
    "four",
    "blender",
    "immersion_blender",
    "food_processor",
    "microwave",
    "slow_cooker",
    "ice_cream_maker",
    "thermomix",
    "sous_vide",
    "barbecue",
    "plancha",
    "stovetop",
})

# Read aliases: accepted on read, normalized to canonical (§4, §5, §7).
READ_ALIASES = {
    "oven": "four",
    "instant_pot": "pressure_cooker",
    "cookeo": "pressure_cooker",
}

KNOWN_KEYS = CANONICAL_KEYS | frozenset(READ_ALIASES)

# Generic French UI labels, no brands (§1, §9). `thermomix` keeps its
# established family name; no other label may carry a brand/model token.
UI_LABELS = {
    "air_fryer": "Air Fryer",
    "stand_mixer": "Robot pâtissier",
    "rice_cooker": "Rice cooker",
    "pizza_oven": "Four à pizza",
    "pressure_cooker": "Autocuiseur / Multicuiseur",
    "four": "Four",
    "blender": "Blender",
    "immersion_blender": "Mixeur plongeant",
    "food_processor": "Robot multifonction",
    "microwave": "Micro-ondes",
    "slow_cooker": "Mijoteuse",
    "ice_cream_maker": "Machine à glaces",
    "thermomix": "Thermomix",
    "sous_vide": "Sous-vide",
    "barbecue": "Barbecue",
    "plancha": "Plancha",
    "stovetop": "Plaques & Poêles",
}

# Utensils that must never become appliance keys (issue out-of-scope list, §8).
UTENSILS_OUT = frozenset({
    "casserole", "faitout", "cocotte", "poele", "poêle", "sauteuse", "wok",
    "passoire", "saladier", "fouet", "spatule", "mandoline", "rape", "râpe",
    "moules", "plaques", "pierre", "pelle", "balance", "thermometre",
    "thermomètre", "couteaux", "grille de saisie en fonte", "grille en fonte",
    "anneau à charbon", "diffuseur", "diffuseur thermique", "séparateurs à charbon",
    "cheminée d'allumage",
})

CAPABILITY_VALUES = {
    "barbecue": frozenset({"charcoal_kettle", "gas_grill"}),
    "sous_vide": frozenset({"standard", "anova_precision_cooker"}),
    "ice_cream_maker": frozenset({"standard", "ninja_swirl_nc701eu"}),
}
FUEL_REQUIREMENTS = {
    "charcoal": frozenset({"briquettes"}),
    "smoking_wood": frozenset({"oak"}),
}

# Minimum origin/main corpus inventory (Lane A audit, re-verified here).
# These counts are deletion floors, not an exact snapshot: adding a recipe must
# not re-pin every appliance count (same policy as the catalog floors in
# #547/#548). Dropping a declaration below its floor still fails.
# thermomix re-pinned 63 -> 87 after the #492 wave (24 new TM31 hits,
# verified one by one against the merged corpus; all other counts unchanged).
# #493 wave: thermomix 87 -> 112 (+25: 8 A2 + 1 puree + 5 B1 + 5 B2 + 6 C,
# all TM31-declared; 3 bouillons/fond + caramel carry no appliances block,
# matching main-corpus stovetop practice), stand_mixer 0 -> 7 (A1 pates,
# [standard]); all other counts unchanged.
# Issue #540 adds one TM5/TM6/TM7 Thermomix recipe.
# Lane D recipe migration (issue #495):
# - air_fryer: 0 -> 15 (15 air-fryer-*.gram recipes declared)
# - instant_pot (7) migrated to pressure_cooker: [instant_pot]
# - cookeo (1) migrated to pressure_cooker: [cookeo]
# - pressure_cooker: 0 -> 8
# - #530 adds one barbecue: [charcoal_kettle] recipe
# - #521 adds three barbecue recipes (two charcoal_kettle, one gas_grill) and one plancha
# #661 withdraws unqualified sous-vide recipes (docs/sous-vide-safety-qualification-661.md):
# sous_vide 6 -> 1 after the #666 temporary recipe withdrawals; souris d’agneau remains.
EXPECTED_KEY_COUNTS = {
    "thermomix": 113,
    "four": 21,
    "pizza_oven": 20,
    "pressure_cooker": 8,
    "air_fryer": 15,
    "sous_vide": 1,
    "rice_cooker": 1,
    "stand_mixer": 7,
    "barbecue": 4,
    "plancha": 1,
}

BRAND_TOKENS = (
    "ooni", "koda", "fyra", "karu", "roccbox", "gozney", "cookeo",
    "instant pot", "instant_pot", "anova", "moulinex", "magimix",
    "weber", "master touch", "master_touch", "ninja", "creami", "nc701eu",
)


# --- Minimal reference implementation of the contract ---

def ice_cream_token(value):
    return value.strip().lower().replace("-", "_") if isinstance(value, str) else None


def ice_cream_requirements(values):
    """Require a nonempty list of known capabilities; never degrade to a wildcard."""
    if not isinstance(values, list) or not values:
        raise ValueError("ice_cream_maker requires a nonempty capability list")
    normalized = [ice_cream_token(value) for value in values]
    if any(value not in CAPABILITY_VALUES["ice_cream_maker"] for value in normalized):
        raise ValueError("unknown ice_cream_maker capability")
    return list(dict.fromkeys(normalized))

def parse_appliances_block(text):
    """Parse every top-level ``appliances:`` dict in a .gram source.

    Returns a list of dicts ``{key: [values]}`` supporting both inline
    (``key: [a, b]``) and block-list (``key:\\n  - a``) syntax.
    """
    blocks = []
    for match in re.finditer(r"^appliances:\s*\n((?:^[ \t]+\S.*\n?)+)", text, re.M):
        parsed = {}
        current = None
        for line in match.group(1).splitlines():
            keyed = re.match(r"^\s{2}(\w+)\s*:\s*(.*)$", line)
            item = re.match(r"^\s+-\s+(\S.*)$", line)
            if keyed and not line.startswith("   ") and not line.startswith("\t "):
                # Two-space top-level key; deeper lines belong to variants.
                if len(line) - len(line.lstrip()) != 2:
                    break
                current = keyed.group(1)
                rest = keyed.group(2).strip()
                if rest.startswith("["):
                    parsed[current] = [v.strip() for v in rest.strip("[]").split(",") if v.strip()]
                    current = None
                else:
                    parsed[current] = []
            elif item and current is not None:
                parsed[current].append(item.group(1).strip())
            else:
                break
        blocks.append(parsed)
    return blocks


def normalize_appliances(raw):
    """Normalize a raw appliances dict to canonical keys/values.

    - ``oven`` -> ``four``; ``instant_pot``/``cookeo`` keys fold into
      ``pressure_cooker`` (merging values when both appear);
    - values are lowercased (``Cookeo`` -> ``cookeo``);
    - legacy ``instant_pot_6qt`` model maps to the ``instant_pot`` capability.
    Raises ``ValueError("unknown appliance key: ...")`` on unknown keys.
    """
    normalized = {}
    for key, values in raw.items():
        if key not in KNOWN_KEYS:
            raise ValueError(f"unknown appliance key: {key!r}")
        canonical = READ_ALIASES.get(key, key)
        if canonical == "ice_cream_maker":
            values = ice_cream_requirements(values)
        mapped = []
        for value in values:
            lowered = value.strip().lower()
            if lowered == "instant_pot_6qt":
                lowered = "instant_pot"
            if canonical in CAPABILITY_VALUES:
                lowered = lowered.replace("-", "_")
                if lowered not in CAPABILITY_VALUES[canonical]:
                    raise ValueError(f"unknown {canonical} capability: {lowered!r}")
            mapped.append(lowered)
        normalized.setdefault(canonical, [])
        for value in mapped:
            if value not in normalized[canonical]:
                normalized[canonical].append(value)
    return normalized


def is_satisfied(requirements, user):
    """Filter predicate: does ``user`` equipment satisfy ``requirements``?

    Both are canonical ``{key: [values]}`` dicts (requirements normalized via
    :func:`normalize_appliances`; user profile uses the same shape, where a
    generic family ownership is ``[standard]`` and multi-model ownership
    lists each capability, e.g. ``[instant_pot, cookeo]``).

    - ``blender`` + ``immersion_blender`` combine with OR (either/or offer);
    - ``pizza_oven``: any owned value satisfies any required value;
    - ``pressure_cooker``: intersection of owned/required capabilities;
    - ``ice_cream_maker``: strict named-model match; generic/standard ownership
      covers only standard requirements; no unsupported capability fallback;
    - every other key: ownership of the key (any value) satisfies ``[standard]``
      and exact-value requirements alike (single-value families).
    """
    req = dict(requirements)
    # Blender disjunction: owning either device satisfies a both-listed recipe.
    blend_keys = {"blender", "immersion_blender"} & set(req)
    if len(blend_keys) == 2:
        if "blender" in user or "immersion_blender" in user:
            req = {k: v for k, v in req.items() if k not in blend_keys}
        else:
            return False
    for key, values in req.items():
        if key not in user:
            return False
        if key == "pizza_oven":
            continue  # generic filter matches any model value
        if key == "pressure_cooker":
            if not set(user[key]) & set(values):
                return False
        elif key == "ice_cream_maker":
            try:
                required = ice_cream_requirements(values)
            except ValueError:
                return False
            raw = user[key]
            items = ["generic"] if raw is True else raw if isinstance(raw, list) else []
            owned = {ice_cream_token(value) for value in items}
            known = owned & CAPABILITY_VALUES[key]
            if not ((known or "generic" in owned) and
                    ("standard" in required or known.intersection(required))):
                return False
        elif key in CAPABILITY_VALUES:
            owned = set(user[key])
            if "generic" in owned:
                continue
            if "standard" in values and owned:
                continue
            if not owned.intersection(values):
                return False
        # Other families: key ownership suffices (single-value `[standard]`
        # families and exact model lists such as thermomix TM variants, where
        # any owned model entry counts as family ownership in this contract).
    return True


def normalize_fuel_requirements(raw):
    """Validate the optional fuel_requirements mapping independently."""
    if not isinstance(raw, dict):
        raise ValueError("fuel_requirements must be a mapping")
    normalized = {}
    for fuel_class, raw_values in raw.items():
        if fuel_class not in FUEL_REQUIREMENTS:
            raise ValueError(f"unknown fuel requirement: {fuel_class!r}")
        values = raw_values if isinstance(raw_values, list) else [raw_values]
        if not values or any(value not in FUEL_REQUIREMENTS[fuel_class] for value in values):
            raise ValueError(f"invalid {fuel_class} fuel requirement")
        normalized[fuel_class] = list(dict.fromkeys(values))
    return normalized


def corpus_appliance_hits():
    """Yield ``(recipe_path, key, values)`` for every appliances entry."""
    for path in sorted(RECIPES.glob("*.gram")):
        for block in parse_appliances_block(path.read_text(encoding="utf-8")):
            for key, values in block.items():
                yield path, key, values


def inventory_floor_regressions(counts, floors=EXPECTED_KEY_COUNTS):
    """Return the appliance keys whose corpus count fell below ``floors``.

    Floors catch silent deletions while allowing later recipe additions, so a
    recipe PR only has to declare its appliances truthfully rather than update
    a global snapshot that also depends on unrelated branches.
    """
    return sorted(key for key, minimum in floors.items() if counts.get(key, 0) < minimum)


class ParsingTests(unittest.TestCase):
    def test_new_keys_parse_inline(self):
        blocks = parse_appliances_block("appliances:\n  air_fryer: [standard]\n")
        self.assertEqual(blocks, [{"air_fryer": ["standard"]}])
        for key in ("stand_mixer", "blender", "immersion_blender",
                    "food_processor", "microwave", "slow_cooker"):
            with self.subTest(key=key):
                self.assertEqual(
                    parse_appliances_block(f"appliances:\n  {key}: [standard]\n"),
                    [{key: ["standard"]}],
                )
        self.assertEqual(
            parse_appliances_block("appliances:\n  barbecue: [charcoal_kettle]\n  plancha: [standard]\n"),
            [{"barbecue": ["charcoal_kettle"], "plancha": ["standard"]}],
        )

    def test_barbecue_block_list_values_parse(self):
        self.assertEqual(
            parse_appliances_block("appliances:\n  barbecue:\n  - gas_grill\n"),
            [{"barbecue": ["gas_grill"]}],
        )

    def test_new_keys_normalize_cleanly(self):
        raw = {"air_fryer": ["standard"], "blender": ["standard"],
               "immersion_blender": ["standard"], "slow_cooker": ["standard"]}
        self.assertEqual(normalize_appliances(raw), raw)

    def test_block_list_syntax_parses(self):
        text = "appliances:\n  thermomix:\n  - TM5\n  - TM6\n"
        self.assertEqual(
            parse_appliances_block(text), [{"thermomix": ["TM5", "TM6"]}]
        )

    def test_unknown_keys_fail_closed_with_explicit_message(self):
        self.assertEqual(normalize_appliances({"barbecue": ["charcoal_kettle"]}),
                         {"barbecue": ["charcoal_kettle"]})
        with self.assertRaisesRegex(ValueError, "unknown appliance key: 'barbacue'"):
            normalize_appliances({"barbacue": ["standard"]})
        with self.assertRaisesRegex(ValueError, "unknown appliance key: 'airfryer'"):
            normalize_appliances({"airfryer": ["standard"]})


class RetrocompatTests(unittest.TestCase):
    def test_every_corpus_key_is_known(self):
        for path, key, _values in corpus_appliance_hits():
            self.assertIn(key, KNOWN_KEYS, f"{path.name}: {key}")

    def test_corpus_inventory_meets_audit_floors(self):
        from collections import Counter
        counts = Counter()
        for _path, key, _values in corpus_appliance_hits():
            counts[key] += 1
        regressions = inventory_floor_regressions(counts)
        self.assertEqual(
            regressions, [],
            f"appliance inventory fell below the audited floors: {regressions}",
        )

    def test_inventory_floors_reject_deletions_and_allow_additions(self):
        self.assertEqual(inventory_floor_regressions(EXPECTED_KEY_COUNTS), [])
        with_addition = {
            **EXPECTED_KEY_COUNTS,
            "sous_vide": EXPECTED_KEY_COUNTS["sous_vide"] + 5,
        }
        self.assertEqual(inventory_floor_regressions(with_addition), [])
        deleted = {
            **EXPECTED_KEY_COUNTS,
            "sous_vide": EXPECTED_KEY_COUNTS["sous_vide"] - 1,
        }
        self.assertEqual(inventory_floor_regressions(deleted), ["sous_vide"])

    def test_every_corpus_value_list_is_nonempty_strings(self):
        for path, key, values in corpus_appliance_hits():
            self.assertTrue(values, f"{path.name}: {key} has no values")
            for value in values:
                self.assertIsInstance(value, str)
                self.assertTrue(value.strip(), f"{path.name}: {key} has blank value")

    def test_existing_keys_keep_working_after_normalization(self):
        for path, key, values in corpus_appliance_hits():
            with self.subTest(recipe=path.name, key=key):
                normalized = normalize_appliances({key: values})
                self.assertTrue(normalized)  # nothing dropped, nothing rejected


class AliasTests(unittest.TestCase):
    def test_oven_is_a_read_alias_for_four(self):
        self.assertEqual(normalize_appliances({"oven": ["standard"]}),
                         {"four": ["standard"]})
        self.assertEqual(
            normalize_appliances({"oven": ["standard, chaleur-tournante"]}),
            normalize_appliances({"four": ["standard, chaleur-tournante"]}),
        )

    def test_four_values_preserved(self):
        normalized = normalize_appliances(
            {"four": ["standard", "chaleur-tournante", "convection"]})
        self.assertEqual(
            normalized, {"four": ["standard", "chaleur-tournante", "convection"]}
        )

    def test_oven_user_satisfies_four_recipe(self):
        recipe = normalize_appliances({"four": ["standard"]})
        self.assertTrue(is_satisfied(recipe, {"four": ["standard"]}))


class PizzaMatchingTests(unittest.TestCase):
    def test_generic_filter_matches_any_brand_model(self):
        recipe = normalize_appliances(
            {"pizza_oven": ["ooni", "koda", "fyra", "karu", "roccbox", "gozney"]})
        self.assertTrue(is_satisfied(recipe, {"pizza_oven": ["standard"]}))
        self.assertTrue(is_satisfied(recipe, {"pizza_oven": ["ooni"]}))

    def test_missing_pizza_oven_blocks(self):
        recipe = normalize_appliances({"pizza_oven": ["ooni"]})
        self.assertFalse(is_satisfied(recipe, {"four": ["standard"]}))

    def test_corpus_pizza_values_preserved(self):
        for path, key, values in corpus_appliance_hits():
            if key == "pizza_oven":
                self.assertEqual(
                    sorted(v.lower() for v in values),
                    ["fyra", "gozney", "karu", "koda", "ooni", "roccbox"],
                    path.name,
                )


class BlenderDisjunctionTests(unittest.TestCase):
    def test_either_device_satisfies_both_listed(self):
        recipe = normalize_appliances(
            {"blender": ["standard"], "immersion_blender": ["standard"]})
        self.assertTrue(is_satisfied(recipe, {"blender": ["standard"]}))
        self.assertTrue(is_satisfied(recipe, {"immersion_blender": ["standard"]}))

    def test_neither_device_blocks(self):
        recipe = normalize_appliances(
            {"blender": ["standard"], "immersion_blender": ["standard"]})
        self.assertFalse(is_satisfied(recipe, {"stovetop": ["standard"]}))

    def test_no_false_block_for_single_device_owner(self):
        # Single-device owners are the norm: each alone must pass.
        for owned in ({"blender": ["standard"]}, {"immersion_blender": ["standard"]}):
            with self.subTest(owned=owned):
                self.assertTrue(is_satisfied(
                    {"blender": ["standard"], "immersion_blender": ["standard"]},
                    owned,
                ))


class PressureCookerTests(unittest.TestCase):
    def test_size_model_maps_to_capability(self):
        self.assertEqual(normalize_appliances({"instant_pot": ["instant_pot_6qt"]}),
                         {"pressure_cooker": ["instant_pot"]})

    def test_brand_cased_cookeo_normalizes(self):
        self.assertEqual(normalize_appliances({"cookeo": ["Cookeo"]}),
                         {"pressure_cooker": ["cookeo"]})

    def test_exact_model_matching(self):
        self.assertTrue(is_satisfied({"pressure_cooker": ["instant_pot"]},
                                     {"pressure_cooker": ["instant_pot"]}))
        self.assertFalse(is_satisfied({"pressure_cooker": ["cookeo"]},
                                      {"pressure_cooker": ["instant_pot"]}))

    def test_either_or_list_does_not_false_block(self):
        recipe = {"pressure_cooker": ["instant_pot", "cookeo"]}
        self.assertTrue(is_satisfied(recipe, {"pressure_cooker": ["instant_pot"]}))
        self.assertTrue(is_satisfied(recipe, {"pressure_cooker": ["cookeo"]}))

    def test_traditional_standard_stays_distinct(self):
        self.assertTrue(is_satisfied({"pressure_cooker": ["standard"]},
                                     {"pressure_cooker": ["standard"]}))
        self.assertFalse(is_satisfied({"pressure_cooker": ["standard"]},
                                      {"pressure_cooker": ["instant_pot"]}))


class BbqAndSousVideTests(unittest.TestCase):
    def test_barbecue_capabilities_match_only_their_own_model(self):
        kettle = normalize_appliances({"barbecue": ["charcoal_kettle"]})
        gas = normalize_appliances({"barbecue": ["gas_grill"]})
        self.assertTrue(is_satisfied(kettle, {"barbecue": ["charcoal_kettle"]}))
        self.assertFalse(is_satisfied(kettle, {"barbecue": ["gas_grill"]}))
        self.assertTrue(is_satisfied(gas, {"barbecue": ["gas_grill"]}))
        self.assertFalse(is_satisfied(gas, {"barbecue": ["charcoal_kettle"]}))
        self.assertTrue(is_satisfied(kettle, {"barbecue": ["generic"]}))

    def test_plancha_is_independent_from_gas_grill(self):
        plancha = normalize_appliances({"plancha": ["standard"]})
        self.assertTrue(is_satisfied(plancha, {"plancha": ["standard"]}))
        self.assertFalse(is_satisfied(plancha, {"barbecue": ["gas_grill"]}))

    def test_generic_sous_vide_and_anova_specific_matching(self):
        generic = normalize_appliances({"sous_vide": ["standard"]})
        anova = normalize_appliances({"sous_vide": ["anova_precision_cooker"]})
        self.assertTrue(is_satisfied(generic, {"sous_vide": ["standard"]}))
        self.assertTrue(is_satisfied(generic, {"sous_vide": ["anova_precision_cooker"]}))
        self.assertFalse(is_satisfied(anova, {"sous_vide": ["standard"]}))
        self.assertTrue(is_satisfied(anova, {"sous_vide": ["generic"]}))

    def test_unknown_capability_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown barbecue capability"):
            normalize_appliances({"barbecue": ["weber_kettle"]})


class IceCreamMakerTests(unittest.TestCase):
    family = "ice_cream_maker"
    model = "ninja_swirl_nc701eu"

    def test_canonical_family_and_nonbranded_primary_label(self):
        self.assertIn(self.family, CANONICAL_KEYS)
        self.assertEqual(UI_LABELS[self.family], "Machine à glaces")
        self.assertEqual(CAPABILITY_VALUES[self.family], {"standard", self.model})
        self.assertNotIn("creami", READ_ALIASES)
        self.assertNotIn("ninja_swirl", READ_ALIASES)

    def test_inline_block_and_canonical_value_normalization(self):
        for source in (
            "appliances:\n  ice_cream_maker: [ninja_swirl_nc701eu]\n",
            "appliances:\n  ice_cream_maker:\n  - ninja_swirl_nc701eu\n",
        ):
            self.assertEqual(parse_appliances_block(source), [{self.family: [self.model]}])
            self.assertEqual(normalize_appliances(parse_appliances_block(source)[0]), {self.family: [self.model]})
        self.assertEqual(normalize_appliances({
            self.family: ["NINJA_SWIRL_NC701EU", "ninja-swirl-nc701eu"],
        }), {self.family: [self.model]})

    def test_unknown_or_malformed_requirements_never_become_generic(self):
        for key in ("ninja_swirl", "creami", "ninja_creami", "sorbetiere"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "unknown appliance key"):
                normalize_appliances({key: [self.model]})
        for values in (
            [], True, self.model, ["generic"], ["creami"],
            ["ninja_creami_nc300eu"], ["ninja_swirl_nc702eu"],
            [self.model, "typo"], [[self.model]], [self.model, [self.model]],
            [{"model": self.model}], [None],
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                normalize_appliances({self.family: values})
            self.assertFalse(is_satisfied({self.family: values}, {self.family: [self.model]}))

    def test_generic_and_exact_ownership_are_distinct(self):
        generic = {self.family: ["standard"]}
        specific = {self.family: [self.model]}
        for value in (True, ["generic"], ["standard"], [self.model],
                      ["NINJA_SWIRL_NC701EU"], ["standard", self.model]):
            self.assertTrue(is_satisfied(generic, {self.family: value}), value)
        for value in (False, None, [], ["generic"], ["standard"], True,
                      ["creami"], ["ninja_creami_nc300eu"], ["ninja_swirl_nc702eu"],
                      [[self.model]], [["generic"]], [{"model": self.model}], self.model):
            self.assertFalse(is_satisfied(specific, {self.family: value}), value)
        for value in ([self.model], ["NINJA_SWIRL_NC701EU"], ["ninja-swirl-nc701eu"],
                      ["standard", self.model], [self.model, ["typo"]]):
            self.assertTrue(is_satisfied(specific, {self.family: value}), value)
        for invalid in ({}, {self.family: False}, {self.family: ["creami"]},
                        {self.family: ["ninja_creami_nc300eu"]}, {self.family: []},
                        {self.family: [["standard"]]}, {"ninja_swirl": [self.model]}):
            self.assertFalse(is_satisfied(generic, invalid), invalid)
            self.assertFalse(is_satisfied(specific, invalid), invalid)

    def test_blender_disjunction_does_not_weaken_exact_requirement(self):
        recipe = {
            self.family: [self.model],
            "blender": ["standard"],
            "immersion_blender": ["standard"],
        }
        for blender in ("blender", "immersion_blender"):
            self.assertTrue(is_satisfied(recipe, {self.family: [self.model], blender: ["standard"]}))
            self.assertFalse(is_satisfied(recipe, {self.family: ["standard"], blender: ["standard"]}))
            self.assertFalse(is_satisfied(recipe, {blender: ["standard"]}))
        self.assertFalse(is_satisfied(recipe, {self.family: [self.model]}))

class FuelContractTests(unittest.TestCase):
    def test_fuels_are_structured_outside_appliances_and_ingredients(self):
        self.assertEqual(
            normalize_fuel_requirements({"charcoal": ["briquettes"], "smoking_wood": ["oak"]}),
            {"charcoal": ["briquettes"], "smoking_wood": ["oak"]},
        )
        with self.assertRaisesRegex(ValueError, "unknown fuel requirement"):
            normalize_fuel_requirements({"appliances": ["barbecue"]})
        with self.assertRaisesRegex(ValueError, "unknown fuel requirement"):
            normalize_fuel_requirements({"ingredients": ["briquettes"]})
        with self.assertRaisesRegex(ValueError, "invalid smoking_wood"):
            normalize_fuel_requirements({"smoking_wood": ["hickory"]})


class UtensilTests(unittest.TestCase):
    def test_no_utensil_is_an_appliance_key_in_corpus(self):
        for path, key, _values in corpus_appliance_hits():
            self.assertNotIn(key.lower(), UTENSILS_OUT, path.name)

    def test_standard_utensil_recipes_never_blocked(self):
        # A recipe with no appliances block (utensils only) is satisfied by
        # any equipment profile, including the bare default.
        bare = {"stovetop": ["standard"]}
        without_block = [
            p for p in sorted(RECIPES.glob("*.gram"))
            if not parse_appliances_block(p.read_text(encoding="utf-8"))
        ]
        self.assertTrue(without_block, "expected utensil-only recipes in corpus")
        for path in without_block:
            with self.subTest(recipe=path.name):
                self.assertTrue(is_satisfied({}, bare))

    def test_bbq_accessories_remain_out_of_the_appliance_vocabulary(self):
        for accessory in ("anneau à charbon", "diffuseur thermique", "séparateurs à charbon",
                          "cheminée d'allumage", "grille de saisie en fonte"):
            self.assertIn(accessory, UTENSILS_OUT)
            with self.subTest(accessory=accessory), self.assertRaises(ValueError):
                normalize_appliances({accessory: ["standard"]})


class UILabelTests(unittest.TestCase):
    def test_labels_cover_all_contract_families(self):
        for key in ("air_fryer", "stand_mixer", "rice_cooker", "pizza_oven",
                    "pressure_cooker", "four", "blender", "immersion_blender",
                    "food_processor", "microwave", "slow_cooker", "barbecue", "plancha",
                    "ice_cream_maker"):
            self.assertIn(key, UI_LABELS, key)

    def test_no_brands_in_primary_labels(self):
        for key in CANONICAL_KEYS:
            if key == "thermomix":
                continue  # established family name, documented in §9
            for token in BRAND_TOKENS:
                self.assertNotIn(token, key.lower(), f"canonical appliance key carries a brand: {key}")
        for key, label in UI_LABELS.items():
            if key == "thermomix":
                continue  # established family name, documented in §9
            for token in BRAND_TOKENS:
                self.assertNotIn(token, label.lower(),
                                 f"label for {key} carries a brand: {label}")


class ApplianceAssetTests(unittest.TestCase):
    def test_p0_appliance_assets_exist(self):
        utensils_dir = ROOT / "static" / "icons" / "utensils"
        slugs = (
            "four", "air-fryer", "plaque-cuisson",
            "four-a-pizza", "barbecue", "plancha", "cuiseur-riz",
            "thermomix-tm31", "thermomix-tm5", "thermomix-tm6", "thermomix-tm7",
            "autocuiseur-traditionnel", "instant-pot", "cookeo",
            "thermoplongeur", "thermoplongeur-anova",
            "barbecue-kettle-charbon", "barbecue-grill-gaz",
        )
        for slug in slugs:
            for ext in (".webp", ".png", "-128.png"):
                path = utensils_dir / f"{slug}{ext}"
                self.assertTrue(path.is_file(), f"Missing appliance asset: {path}")


if __name__ == "__main__":
    unittest.main()
