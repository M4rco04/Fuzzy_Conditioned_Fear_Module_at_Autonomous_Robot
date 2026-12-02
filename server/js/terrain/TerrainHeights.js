/**
 * Pure cube height and cell-position formulas shared by the renderer and tests.
 */
export function legacyCubeHeight(elevation, minimum, range) {
  return 0.15 + ((elevation - minimum) / range) * 2.5;
}

export function gorgeCubeHeight(heightMetres, metresPerUnit, exaggeration = 1) {
  return (heightMetres / metresPerUnit) * exaggeration;
}

export function centeredCellPosition(cell, width, height) {
  return [
    cell.x - (width - 1) / 2,
    cell.y - (height - 1) / 2,
  ];
}
