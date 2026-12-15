/**
 * Hex distances on the map of the simulation (src/model/types.py, Mesa's
 * odd-q offset layout). The viewer draws the cells on a square grid, so the
 * neighbours of a cell cannot be read off the picture.
 */

/**
 * @param {[number, number]} a Grid cell.
 * @param {[number, number]} b Grid cell.
 * @returns {number} Number of moves between the cells.
 */
export function hexDistance([ax, ay], [bx, by]) {
  const dq = ax - bx;
  const dr = (ay - (ax + (ax & 1)) / 2) - (by - (bx + (bx & 1)) / 2);
  return (Math.abs(dq) + Math.abs(dr) + Math.abs(dq + dr)) / 2;
}

/**
 * Cells of the map at most `radius` moves from `center`, with their distance.
 *
 * @param {[number, number]} center Grid cell.
 * @param {number} radius Distance in cells.
 * @param {{width: number, height: number}} map Map size in cells.
 * @returns {{cell: [number, number], distance: number}[]}
 */
export function cellsWithin(center, radius, { width, height }) {
  const cells = [];
  const [cx, cy] = center;
  // One move changes neither coordinate by more than 1.
  for (let x = Math.max(0, cx - radius); x <= Math.min(width - 1, cx + radius); x += 1) {
    for (let y = Math.max(0, cy - radius); y <= Math.min(height - 1, cy + radius); y += 1) {
      const distance = hexDistance(center, [x, y]);
      if (distance <= radius) {
        cells.push({ cell: [x, y], distance });
      }
    }
  }
  return cells;
}
