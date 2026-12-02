/**
 * Pure partitioning for hybrid gorge terrain rendering.
 */
export function partitionGorgeCells(terrain) {
  const { width, height, cells, gorge_role: roles } = terrain;
  if (
    !Number.isInteger(width)
    || !Number.isInteger(height)
    || width <= 0
    || height <= 0
    || !Array.isArray(cells)
    || !Array.isArray(roles)
    || roles.length !== width * height
  ) {
    throw new TypeError("Invalid gorge terrain payload");
  }

  const cubeCells = [];
  const meshCells = [];
  const seen = new Set();
  for (const cell of cells) {
    const { x, y } = cell;
    if (
      !Number.isInteger(x)
      || !Number.isInteger(y)
      || x < 0
      || x >= width
      || y < 0
      || y >= height
    ) {
      throw new TypeError("Gorge terrain contains an invalid cell coordinate");
    }
    const key = `${x},${y}`;
    if (seen.has(key)) {
      throw new TypeError(`Gorge terrain contains duplicate cell ${key}`);
    }
    seen.add(key);

    const role = roles[x * height + y];
    if (role === 0) {
      cubeCells.push(cell);
    } else if (role === 1 || role === 2 || role === 3) {
      meshCells.push(cell);
    } else {
      throw new TypeError(`Gorge terrain has invalid role ${role} at ${key}`);
    }
  }

  if (seen.size !== width * height) {
    throw new TypeError("Gorge terrain payload does not contain every cell");
  }
  return { cubeCells, meshCells };
}
