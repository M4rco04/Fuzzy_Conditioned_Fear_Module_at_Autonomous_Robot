"""Terrain JSON serialization shared by the static and live server paths."""

from __future__ import annotations

from typing import Any

import numpy as np

from src.environment.gorges import ELEVATION_UNIT_M
from src.model.model import MarsSimulation


def terrain_payload_from_model(model: MarsSimulation) -> dict[str, Any]:
    """Serialize the model's terrain using the existing API contract."""

    from src.navigation.shelter import is_shelter

    cells: list[dict[str, Any]] = []
    shelters: list[list[int]] = []
    for x in range(model.grid.width):
        for y in range(model.grid.height):
            terrain = model.terrain_at((x, y))
            if terrain is None:
                raise RuntimeError(f"No terrain generated for cell ({x}, {y})")
            cell = {
                "x": x,
                "y": y,
                "type": type(terrain).__name__,
                "color": terrain.color,
                "elevation": float(terrain.elevation),
                "elevation_m": float(terrain.elevation) * ELEVATION_UNIT_M,
                "slope": float(terrain.slope),
            }
            if model.config.procedural_gorges_enabled:
                cell["height_m"] = float(
                    model._procedural_generator.final_height_m[x, y]
                )
            cells.append(cell)
            if is_shelter(model, (x, y)):
                shelters.append([x, y])
    payload = {
        "width": model.grid.width,
        "height": model.grid.height,
        "cells": cells,
        # Cells that shelter a rover from meteors and lightning (safe
        # regolith next to large boulders). A boulder left by rocks makes new
        # ones: the snapshot then carries the whole list again.
        "shelters": shelters,
    }
    if model.config.procedural_gorges_enabled:
        generator_layout = getattr(getattr(model, "_gorge_generator", None), "gorge_layout", None)
        procedural = getattr(model, "_procedural_generator", None)
        if procedural is not None:
            generator_layout = procedural.gorge_layout
        if generator_layout is not None:
            payload["gorge_role"] = [
                int(generator_layout.role[x, y])
                for x in range(model.grid.width)
                for y in range(model.grid.height)
            ]
        payload["elevation_unit_m"] = ELEVATION_UNIT_M
        procedural = getattr(model, "_procedural_generator", None)
        if procedural is not None:
            heights = np.asarray(procedural.final_height_m, dtype=np.float64)
            payload["height_min_m"] = 0.0
            payload["height_max_m"] = float(heights.max())
            payload["cell_m"] = float(procedural.cell_m)
            payload["view_metres_per_unit"] = 20.0
    return payload


def generate_terrain_grid(
    width: int,
    height: int,
    model: MarsSimulation | None = None,
) -> dict[str, Any]:
    """Backward-compatible terrain generator used by tests/show_map."""

    if model is None:
        model = MarsSimulation(width=width, height=height, num_rovers=0)
    return terrain_payload_from_model(model)


__all__ = ["generate_terrain_grid", "terrain_payload_from_model"]
