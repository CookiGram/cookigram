/**
 * Weekly nutrition-profile compass (CookiGram/cookigram#509, parent
 * CookiGram/cookigram-core#373 §7). Counts only planned meals that HAVE a
 * profile; `balanced` stays a distinct category; null/exempt profiles are
 * never invented; zero classified meals shows counts only (no percentage,
 * no division by zero); display is a compass, never a score.
 */
export const NUTRITION_PROFILE_VALUES = Object.freeze(["vitality", "balanced", "pleasure"]);

export const NUTRITION_PROFILE_LABELS = Object.freeze({
  vitality: "Vitalité",
  balanced: "Équilibré",
  pleasure: "Plaisir",
});

export const isNutritionProfile = value => NUTRITION_PROFILE_VALUES.includes(value);

export const profileFor = recipe => (isNutritionProfile(recipe?.nutrition_profile) ? recipe.nutrition_profile : null);

/** Aggregate planned meal items. `expected` = weekly denominator (0 = unknown). */
export const summarizeWeekProfiles = (items, recipeFor, expected = 0) => {
  const counts = { vitality: 0, balanced: 0, pleasure: 0 };
  let classified = 0;
  for (const item of items) {
    const profile = profileFor(recipeFor(item));
    if (profile) {
      counts[profile] += 1;
      classified += 1;
    }
  }
  const pleasureShare = classified > 0 ? counts.pleasure / classified : null;
  return { ...counts, classified, planned: items.length, expected, pleasureShare };
};

/** Descriptive wording only: `22 % plaisir` (+ repère, never a goal). */
export const formatPleasureShare = share => {
  if (share === null || share === undefined || !Number.isFinite(share)) return "";
  return `${Math.round(share * 100)} % plaisir`;
};

export const formatWeekCoverage = (planned, expected) => {
  if (!Number.isFinite(expected) || expected <= 0) return `${planned} repas planifiés`;
  return `${planned} repas planifiés sur ${expected}`;
};

// A numeric subtotal is not a reliable daily contribution without an explicit
// positive reliability flag. Reject contradictory or malformed coverage too.
const nutritionMarkedPartial = recipe => {
  const nutrition = recipe?.nutrition;
  const coverage = nutrition?.coverage_pct;
  return nutrition?.is_reliable !== true
    || nutrition?.confidence === "partial"
    || (coverage !== undefined && (typeof coverage !== "number" || coverage !== 100));
};

const caloriesFor = recipe => {
  const value = recipe?.nutrition?.calories;
  if (typeof value !== "number" && typeof value !== "string") return null;
  if (typeof value === "string" && value.trim() === "") return null;
  const calories = typeof value === "number" ? value : Number(value);
  return Number.isFinite(calories) && calories >= 0 ? calories : null;
};

/**
 * Return a daily estimate only when every planned recipe has a usable,
 * explicitly reliable value. A usable but unconfirmed subtotal gets an
 * explanation without any numeric daily estimate. Preserve the existing
 * hidden state when values are simply absent/unusable (e.g. loading).
 * Nutrition in recipes.json is expressed per portion; the planner currently
 * has no separate portion selector, so the detail states that scope explicitly.
 */
export const summarizeDayNutrition = (slots, recipeFor) => {
  const entries = slots.flatMap(({ moment, items }) => items.map(item => {
    const recipe = recipeFor(item);
    return { moment, item, recipe, calories: caloriesFor(recipe) };
  }));
  if (!entries.length) return null;
  const blocked = entries.filter(entry => entry.calories === null || nutritionMarkedPartial(entry.recipe));
  if (blocked.length) {
    if (!blocked.some(entry => entry.calories !== null)) return null;
    return {
      total: null,
      partial: true,
      entries: blocked.map(entry => ({
        moment: entry.moment,
        title: entry.recipe?.title || entry.item.title || entry.item.slug,
      })),
    };
  }
  return {
    total: Math.round(entries.reduce((sum, entry) => sum + entry.calories, 0)),
    entries: entries.map(entry => ({
      moment: entry.moment,
      title: entry.recipe.title || entry.item.title || entry.item.slug,
      calories: Math.round(entry.calories),
    })),
  };
};
