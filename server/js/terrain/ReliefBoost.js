/**
 * Pure display-only plateau relief scaling.
 */
export const PLATEAU_RELIEF_TARGET_UNITS = 2.0;
const AUTO_BOOST_MIN = 1;
const AUTO_BOOST_MAX = 4;
const OVERRIDE_BOOST_MAX = 6;

export function clampReliefBoost(value, maximum = OVERRIDE_BOOST_MAX) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return AUTO_BOOST_MIN;
  }
  return Math.max(AUTO_BOOST_MIN, Math.min(maximum, parsed));
}

export function automaticReliefBoost(plateauRangeUnits) {
  if (!Number.isFinite(plateauRangeUnits) || plateauRangeUnits <= 1e-9) {
    return 1;
  }
  return Math.max(
    AUTO_BOOST_MIN,
    Math.min(AUTO_BOOST_MAX, PLATEAU_RELIEF_TARGET_UNITS / plateauRangeUnits),
  );
}

export function displayHeightM(heightM, lowestPlateauHeightM, boostFactor) {
  if (heightM <= lowestPlateauHeightM) {
    return heightM;
  }
  return lowestPlateauHeightM
    + clampReliefBoost(boostFactor) * (heightM - lowestPlateauHeightM);
}

export function reliefBoostForTerrain(terrain, search = "") {
  const { height, cells, gorge_role: roles } = terrain;
  const scale = Number(terrain.view_metres_per_unit) || 20;
  let lowestPlateauHeightM = Infinity;
  let highestPlateauHeightM = -Infinity;

  for (const cell of cells) {
    if (roles[cell.x * height + cell.y] !== 0) {
      continue;
    }
    const heightM = Number(cell.height_m);
    lowestPlateauHeightM = Math.min(lowestPlateauHeightM, heightM);
    highestPlateauHeightM = Math.max(highestPlateauHeightM, heightM);
  }
  if (!Number.isFinite(lowestPlateauHeightM)) {
    throw new TypeError("Gorge terrain must contain plateau cells");
  }

  const plateauRangeUnits = (highestPlateauHeightM - lowestPlateauHeightM) / scale;
  const automaticBoost = automaticReliefBoost(plateauRangeUnits);
  const override = new URLSearchParams(search).get("relief");
  const parsedOverride = override === null ? NaN : Number(override);
  const boostFactor = Number.isFinite(parsedOverride)
    ? clampReliefBoost(parsedOverride)
    : automaticBoost;

  return {
    lowestPlateauHeightM,
    highestPlateauHeightM,
    plateauRangeUnits,
    boostFactor,
    overridden: Number.isFinite(parsedOverride),
  };
}
