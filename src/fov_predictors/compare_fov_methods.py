"""
Compare the FOV tile visibility results from:
  1. fov_tiles.py (standalone: loads PLY, computes FOV + proportions)
  2. base.py     (FovPredictor._points_in_fov + tile_fov_proportion)

Runs both methods on the same frames/poses and compares output.
"""

import sys
import os
import json

import numpy as np
from pathlib import Path

import pandas as pd

# Repo layout: <repo>/src/fov_predictors/<this file> -> <repo>/src
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scipy.spatial.transform import Rotation as R
from fov_predictors.base import FovPredictor
from fov_predictors import fov_tiles
from core.media_segment import TileComponentOptions, TileBounds

# ────────────────────────────────────────────────────────────────
# Configuration
# ────────────────────────────────────────────────────────────────
CSV_PATH = str(fov_tiles.FOV_TRACES_DIR / "P05" / "loop_1.csv")
TILE_BOUNDS_JSON = fov_tiles.TILE_BOUNDS_JSON
SUBSAMPLE = 10

# Test frames: pick a few from different segments to show variation
TEST_FRAMES = [0, 15, 45, 70, 100, 150, 200, 250, 299]


def build_tile_objects(seg_bounds):
    """Build TileComponentOptions objects matching base.py's expected interface."""
    tiles = []
    for tid in range(16):
        b = seg_bounds[str(tid)]
        bounds = TileBounds(
            min_corner=tuple(b["min"]),
            max_corner=tuple(b["max"]),
        )
        tile = TileComponentOptions(
            tile_id=str(tid),
            segment_idx=0,
            bounds=bounds,
            component_options={},
        )
        tiles.append(tile)
    return tiles


def main():
    df = pd.read_csv(CSV_PATH)
    all_seg_bounds = fov_tiles.load_all_segment_bounds()

    print("=" * 100)
    print("COMPARISON: fov_tiles.py  vs  base.py (FovPredictor)")
    print("=" * 100)
    print(f"CSV: {CSV_PATH}")
    print(f"Subsample: 1/{SUBSAMPLE}")
    print(f"Test frames: {TEST_FRAMES}")
    print()

    # Cache segment point clouds
    seg_cache = {}

    for frame_num in TEST_FRAMES:
        row = df[df["FrameNumber"] == frame_num].iloc[0]
        seg = fov_tiles.frame_to_segment(frame_num)
        seg_bounds = all_seg_bounds[seg]

        # Load points (cached per segment)
        if seg not in seg_cache:
            points, tile_ids = fov_tiles.load_segment_representative_points(seg)
            if SUBSAMPLE > 1:
                idx = np.arange(0, len(points), SUBSAMPLE)
                points = points[idx]
                tile_ids = tile_ids[idx]
            seg_cache[seg] = (points, tile_ids)
        points, tile_ids = seg_cache[seg]

        position = np.array([row["HMDPX"], row["HMDPY"], row["HMDPZ"]])
        euler = (row["HMDRX"], row["HMDRY"], row["HMDRZ"])

        # ── Method 1: fov_tiles.py ──
        mask_fovtiles = fov_tiles.points_in_fov(points, position, euler)
        props_fovtiles = fov_tiles.tile_fov_proportion(tile_ids, mask_fovtiles)

        # ── Method 2: base.py ──
        mask_basepy = FovPredictor._points_in_fov(
            points=points,
            position=position,
            forward=None,
            euler_angles=euler,
        )
        tile_objects = build_tile_objects(seg_bounds)
        props_basepy_dict = FovPredictor.tile_fov_proportion(
            tiles=tile_objects,
            mask=mask_basepy,
            points=points,
        )
        # Convert dict to array for comparison
        props_basepy = np.array([props_basepy_dict.get(str(t), 0.0) for t in range(16)])

        # ── Compare ──
        print(f"Frame {frame_num:>3d} (segment {seg:>2d}) | "
              f"Position=({position[0]:.3f}, {position[1]:.3f}, {position[2]:.3f}) | "
              f"Euler=({euler[0]:.1f}, {euler[1]:.1f}, {euler[2]:.1f})")
        print(f"  Points: {len(points)} | In FOV: fov-tiles={mask_fovtiles.sum()}, base.py={mask_basepy.sum()}")
        print(f"  FOV masks match: {np.array_equal(mask_fovtiles, mask_basepy)}")

        # Per-tile comparison
        max_diff = np.max(np.abs(props_fovtiles - props_basepy))
        print(f"  Max proportion difference: {max_diff:.6f}")

        if max_diff > 1e-10:
            print("  ⚠ DIFFERENCES FOUND:")
            for t in range(16):
                if abs(props_fovtiles[t] - props_basepy[t]) > 1e-10:
                    print(f"    Tile {t:>2d}: fov-tiles={props_fovtiles[t]:.4%}  "
                          f"base.py={props_basepy[t]:.4%}  "
                          f"diff={props_fovtiles[t]-props_basepy[t]:+.6f}")
        else:
            print("  ✓ All 16 tile proportions match exactly")

        # Show proportions for tiles with any visibility
        visible = [(t, props_fovtiles[t], props_basepy[t])
                    for t in range(16) if props_fovtiles[t] > 0 or props_basepy[t] > 0]
        if visible:
            print(f"  Visible tiles ({len(visible)}/16):")
            print(f"    {'Tile':>4s}  {'fov-tiles':>10s}  {'base.py':>10s}  {'match':>5s}")
            for t, p1, p2 in visible:
                match = "✓" if abs(p1 - p2) < 1e-10 else "✗"
                print(f"    T{t:>2d}   {p1:>9.2%}   {p2:>9.2%}   {match:>5s}")
        print()

    # Overall summary
    print("=" * 100)
    print("SUMMARY")
    print("=" * 100)


if __name__ == "__main__":
    main()
