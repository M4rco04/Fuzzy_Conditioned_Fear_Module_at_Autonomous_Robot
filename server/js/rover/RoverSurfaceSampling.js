export function surfaceSampleCoordinates(terrain, gridX, gridZ) {
  if (Array.isArray(terrain.gorge_role)) {
    return [gridX, gridZ];
  }
  return [Math.round(gridX), Math.round(gridZ)];
}
