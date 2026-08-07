"""
Compute per-frame tile FOV visibility using actual point cloud data.

Mirrors the logic from base.py:
  1. _points_in_fov(): checks each point against the elliptical FOV cone
  2. tile_fov_proportion(): computes the fraction of each tile's points in the FOV

Uses per-segment tile boundaries (the object moves across segments)
and per-segment PLY point clouds.

Outputs:
  - Per-segment summary with tile proportions
  - Per-frame CSV with per-tile proportions
  - Interactive visibility heatmap (HTML)
"""

import os
import json
import argparse

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from scipy.spatial.transform import Rotation as R

# ────────────────────────────────────────────────────────────────
# 1. Configuration
# ────────────────────────────────────────────────────────────────
import os
from pathlib import Path

# Repo layout: <repo>/src/fov_predictors/<this file> -> <repo>
_REPO_ROOT = Path(__file__).resolve().parents[2]

# Tile geometry produced by V3CTK. Point V3CTK_DATASET_DIR at your V3CTK
# checkout's dataset/ directory, or override the two paths directly.
_V3CTK_DATASET = Path(os.environ.get("V3CTK_DATASET_DIR", _REPO_ROOT.parent / "V3CTK" / "dataset"))
_TILES_BASE = _V3CTK_DATASET / "longdress" / "tiles" / "longdress"

TILE_BOUNDS_JSON = os.environ.get("PRISM_TILE_BOUNDS", str(_TILES_BASE / "tile_boundaries.json"))
PLY_BASE = os.environ.get("PRISM_PLY_BASE", str(_TILES_BASE))

# 6DoF FoV traces; see docs/CONFIG_TESTING_GUIDE.md for how to obtain them.
FOV_TRACES_DIR = Path(os.environ.get(
    "PRISM_FOV_TRACES", _REPO_ROOT / "data" / "fov_traces" / "6DoF-Video-FoV-Dataset" / "Longdress"))

SCALE = 1.8 / 1003
VOXEL_CENTER_X = 281
VOXEL_BASE_Y = 9
VOXEL_CENTER_Z = 170
WORLD_CENTER_X = 0.484
WORLD_CENTER_Z = 0.285

FRAMES_PER_SEGMENT = 30
NUM_SEGMENTS = 10
PLY_FRAME_OFFSET = 1051  # CSV frame 0 → PLY frame 1051

FOV_H = np.deg2rad(97)
FOV_V = np.deg2rad(93)


# ────────────────────────────────────────────────────────────────
# 2. Coordinate conversion
# ────────────────────────────────────────────────────────────────
def voxel_to_world(vx, vy, vz):
    wx = (vx - VOXEL_CENTER_X) * SCALE + WORLD_CENTER_X
    wy = (vy - VOXEL_BASE_Y) * SCALE
    wz = (vz - VOXEL_CENTER_Z) * SCALE + WORLD_CENTER_Z
    return np.array([wx, wy, wz])


def voxel_to_world_arr(pts):
    """Convert (N,3) voxel coords to world coords (vectorized)."""
    out = np.empty_like(pts, dtype=float)
    out[:, 0] = (pts[:, 0] - VOXEL_CENTER_X) * SCALE + WORLD_CENTER_X
    out[:, 1] = (pts[:, 1] - VOXEL_BASE_Y) * SCALE
    out[:, 2] = (pts[:, 2] - VOXEL_CENTER_Z) * SCALE + WORLD_CENTER_Z
    return out


# ────────────────────────────────────────────────────────────────
# 3. Load per-segment tile boundaries
# ────────────────────────────────────────────────────────────────
def load_all_segment_bounds():
    """Load tile boundaries for all 10 segments in world coords.
    Returns dict: seg_idx (1-10) → {tile_id_str → {min, max}}."""
    with open(TILE_BOUNDS_JSON) as f:
        data = json.load(f)
    all_seg = {}
    for seg in range(1, NUM_SEGMENTS + 1):
        tb = {}
        for t in data[str(seg)]:
            tid = t["id"]
            bmin = voxel_to_world(t["xmin"], t["ymin"], t["zmin"])
            bmax = voxel_to_world(t["xmax"], t["ymax"], t["zmax"])
            tb[str(tid)] = {"min": bmin, "max": bmax}
        all_seg[seg] = tb
    return all_seg


def frame_to_segment(frame_num):
    """Map a CSV frame number (0-299) to a segment index (1-10)."""
    return min(frame_num // FRAMES_PER_SEGMENT + 1, NUM_SEGMENTS)


# ────────────────────────────────────────────────────────────────
# 4. Load point cloud from PLY files
# ────────────────────────────────────────────────────────────────
def load_ply_points(filepath):
    """Load an ASCII PLY file, returning (N,3) positions array."""
    n_verts = 0
    header_lines = 0
    with open(filepath) as f:
        for line in f:
            header_lines += 1
            if line.startswith("element vertex"):
                n_verts = int(line.split()[-1])
            if line.strip() == "end_header":
                break

    if n_verts <= 1:
        return np.empty((0, 3))

    positions = []
    with open(filepath) as f:
        for _ in range(header_lines):
            next(f)
        for i, line in enumerate(f):
            if i >= n_verts:
                break
            parts = line.split()
            positions.append([float(parts[0]), float(parts[1]), float(parts[2])])

    return np.array(positions)


def load_frame_points(ply_frame_id):
    """Load all 16 tiles for a given PLY frame.
    Returns: points_world (N,3), tile_ids (N,) — which tile each point belongs to."""
    all_pos = []
    all_tid = []

    for tid in range(16):
        ply_path = os.path.join(PLY_BASE, f"tile_{tid}",
                                f"longdress_vox10_{ply_frame_id}.ply")
        if not os.path.exists(ply_path):
            continue
        pos_v = load_ply_points(ply_path)
        if len(pos_v) == 0:
            continue
        pos_w = voxel_to_world_arr(pos_v)
        all_pos.append(pos_w)
        all_tid.append(np.full(len(pos_w), tid))

    if not all_pos:
        return np.empty((0, 3)), np.empty(0, dtype=int)

    return np.concatenate(all_pos), np.concatenate(all_tid).astype(int)


def load_segment_representative_points(segment):
    """Load the point cloud for the middle frame of a segment.
    Within a segment (same GoP), Point positions are similar, so the middle frame is representative."""
    mid_csv_frame = (segment - 1) * FRAMES_PER_SEGMENT + FRAMES_PER_SEGMENT // 2
    ply_frame_id = mid_csv_frame + PLY_FRAME_OFFSET
    return load_frame_points(ply_frame_id)


# ────────────────────────────────────────────────────────────────
# 5. Points-in-FOV check (mirrors base.py _points_in_fov)
# ────────────────────────────────────────────────────────────────
def points_in_fov(points, position, euler_angles, fov_h=FOV_H, fov_v=FOV_V):
    """
    Vectorized elliptical cone FoV check (matches base.py _points_in_fov).
    Returns boolean mask of shape (N,).
    """
    points_xyz = np.asarray(points)[:, :3]
    N = points_xyz.shape[0]
    position = np.asarray(position, dtype=float)

    rx, ry, rz = euler_angles
    # Use ZYX order to match Unity: Yaw (around Y), Pitch (X), Roll (Z)
    r = R.from_euler("ZYX", [rz, ry, rx], degrees=True)
    forward = r.apply([0, 0, 1])  # Unity forward
    up = r.apply([0, 1, 0])       # Unity up

    forward /= np.linalg.norm(forward)
    up /= np.linalg.norm(up)

    # Right vector
    right = np.cross(forward, up)
    right /= np.linalg.norm(right)

    # Vector from position to each point
    vecs = points_xyz - position
    distances = np.linalg.norm(vecs, axis=1)

    # Avoid division by zero
    mask_nonzero = distances > 1e-8
    if not np.any(mask_nonzero):
        return np.zeros(N, dtype=bool)

    # Normalize
    vecs_norm = vecs[mask_nonzero] / distances[mask_nonzero][:, None]
    x_proj = np.dot(vecs_norm, right)
    y_proj = np.dot(vecs_norm, up)
    z_proj = np.dot(vecs_norm, forward)

    # Only points in front
    mask_front = z_proj > 0

    # Elliptical cone check
    h_limit = np.tan(fov_h / 2)
    v_limit = np.tan(fov_v / 2)
    mask_cone = (x_proj / h_limit) ** 2 + (y_proj / v_limit) ** 2 <= 1

    # Combine masks
    final_mask = np.zeros(N, dtype=bool)
    idx = np.where(mask_nonzero)[0]
    final_mask[idx[mask_front & mask_cone]] = True

    return final_mask


# ────────────────────────────────────────────────────────────────
# 6. Tile FOV proportion (mirrors base.py tile_fov_proportion)
# ────────────────────────────────────────────────────────────────
def tile_fov_proportion(tile_ids, fov_mask, n_tiles=16):
    """
    Compute the proportion of points inside the FoV for each tile.

    Args:
        tile_ids: (N,) array — which tile each point belongs to
        fov_mask: (N,) boolean — which points are in the FoV
        n_tiles: number of tiles

    Returns:
        proportions: (n_tiles,) array of floats in [0, 1]
    """
    proportions = np.zeros(n_tiles)
    for t in range(n_tiles):
        in_tile = tile_ids == t
        total = np.sum(in_tile)
        if total > 0:
            proportions[t] = np.sum(fov_mask[in_tile]) / total
    return proportions


# ────────────────────────────────────────────────────────────────
# 7. Compute per-frame tile visibility proportions
# ────────────────────────────────────────────────────────────────
def compute_per_frame_proportions(df, subsample=1):
    """
    For each frame, load the point cloud for that frame's segment,
    compute FOV mask, then compute per-tile proportions.

    Args:
        df: DataFrame with HMD pose columns
        subsample: keep every Nth point to reduce computation

    Returns:
        proportions: (n_frames, 16) array of proportions
    """
    n_frames = len(df)
    proportions = np.zeros((n_frames, 16))

    # Cache: load point cloud once per segment (points are similar within a GoP)
    seg_cache = {}

    for i in range(n_frames):
        row = df.iloc[i]
        frame_num = int(row["FrameNumber"])
        seg = frame_to_segment(frame_num)

        # Load/cache segment point cloud
        if seg not in seg_cache:
            print(f"  Loading point cloud for segment {seg} …")
            points, tile_ids = load_segment_representative_points(seg)
            if subsample > 1 and len(points) > 0:
                idx = np.arange(0, len(points), subsample)
                points = points[idx]
                tile_ids = tile_ids[idx]
            seg_cache[seg] = (points, tile_ids)
            print(f"    {len(points)} points loaded.")

        points, tile_ids = seg_cache[seg]
        if len(points) == 0:
            continue

        position = np.array([row["HMDPX"], row["HMDPY"], row["HMDPZ"]])
        euler = (row["HMDRX"], row["HMDRY"], row["HMDRZ"])

        # FOV check on all points (mirrors base.py _points_in_fov)
        fov_mask = points_in_fov(points, position, euler)

        # Per-tile proportion (mirrors base.py tile_fov_proportion)
        proportions[i] = tile_fov_proportion(tile_ids, fov_mask)

    return proportions


# ────────────────────────────────────────────────────────────────
# 8. Pretty-print results
# ────────────────────────────────────────────────────────────────
def print_results(df, proportions, threshold=0.0):
    """Print per-segment summaries and per-frame detail."""
    frames = df["FrameNumber"].values

    print("=" * 90)
    print("PER-SEGMENT TILE VISIBILITY — Point-based proportions")
    print(f"(a tile is 'visible' if proportion > {threshold:.0%})")
    print("=" * 90)

    for seg in range(1, NUM_SEGMENTS + 1):
        start_f = (seg - 1) * FRAMES_PER_SEGMENT
        end_f = start_f + FRAMES_PER_SEGMENT - 1
        seg_mask = (frames >= start_f) & (frames <= end_f)
        seg_props = proportions[seg_mask]  # (30, 16)

        # Average proportion per tile across the segment
        avg_prop = seg_props.mean(axis=0)
        # Min/Max per tile
        min_prop = seg_props.min(axis=0)
        max_prop = seg_props.max(axis=0)

        # Tiles with any visibility
        tiles_any = [t for t in range(16) if max_prop[t] > threshold]
        # Tiles visible in all frames
        tiles_all = [t for t in range(16) if min_prop[t] > threshold]

        print(f"\nSegment {seg} (frames {start_f:>3d}–{end_f:>3d}):")
        print(f"  Tiles visible (any frame): {tiles_any}")
        print(f"  Tiles visible (all frames): {tiles_all}")
        print(f"  Avg proportion per tile:")
        for t in range(16):
            if avg_prop[t] > 0:
                print(f"    Tile {t:>2d}: avg={avg_prop[t]:5.1%}  "
                      f"min={min_prop[t]:5.1%}  max={max_prop[t]:5.1%}")

    # Per-frame detail
    print()
    print("=" * 90)
    print("PER-FRAME TILE VISIBILITY (proportion of points in FOV)")
    print("=" * 90)
    for i in range(len(df)):
        f = frames[i]
        seg = frame_to_segment(f)
        props = proportions[i]
        n_vis = np.sum(props > 0)
        # Show tiles with > 0% visibility
        detail = " ".join(f"T{t}:{props[t]:.0%}" for t in range(16) if props[t] > 0)
        print(f"  Frame {f:>3d} (seg {seg:>2d}) | {n_vis:>2d}/16 tiles | {detail}")


# ────────────────────────────────────────────────────────────────
# 9. Save results to CSV
# ────────────────────────────────────────────────────────────────
def save_csv(df, proportions, output_path):
    """Save per-frame tile visibility proportions to CSV."""
    frames = df["FrameNumber"].values
    rows = []
    for i in range(len(df)):
        f = frames[i]
        seg = frame_to_segment(f)
        props = proportions[i]
        row_data = {
            "frame": f,
            "segment": seg,
            "n_visible": int(np.sum(props > 0)),
            "total_proportion": float(props.sum()),
        }
        for t in range(16):
            row_data[f"tile_{t}"] = round(float(props[t]), 4)
        rows.append(row_data)

    out_df = pd.DataFrame(rows)
    out_df.to_csv(output_path, index=False)
    print(f"\nSaved per-frame proportions to: {output_path}")


# ────────────────────────────────────────────────────────────────
# 10. Create visibility heatmap
# ────────────────────────────────────────────────────────────────
def create_heatmap(df, proportions, output_path):
    """Heatmap: frames × tiles, coloured by proportion of points in FOV."""
    frames = df["FrameNumber"].values

    fig = go.Figure()

    fig.add_trace(go.Heatmap(
        z=proportions.T,  # (16, N)
        x=frames,
        y=[f"Tile {t}" for t in range(16)],
        colorscale="Viridis",
        zmin=0, zmax=1,
        colorbar=dict(title="Proportion"),
        hovertemplate="Frame %{x}<br>%{y}<br>Proportion: %{z:.1%}<extra></extra>",
    ))

    # Segment dividers
    for seg in range(1, NUM_SEGMENTS + 1):
        boundary_frame = seg * FRAMES_PER_SEGMENT - 0.5
        if seg < NUM_SEGMENTS:
            fig.add_vline(
                x=boundary_frame,
                line_dash="dash",
                line_color="rgba(255,255,255,0.3)",
                line_width=1,
            )
        mid = (seg - 1) * FRAMES_PER_SEGMENT + FRAMES_PER_SEGMENT / 2
        fig.add_annotation(
            x=mid, y=16.5,
            text=f"Seg {seg}",
            showarrow=False,
            font=dict(color="white", size=10),
            yanchor="bottom",
        )

    fig.update_layout(
        title=dict(
            text="Tile FOV Visibility — Point-based Proportions (per-segment boundaries)",
            font=dict(size=18, color="white"),
        ),
        xaxis=dict(title="Frame", color="white",
                   gridcolor="rgba(255,255,255,0.05)"),
        yaxis=dict(title="Tile", color="white",
                   gridcolor="rgba(255,255,255,0.05)"),
        paper_bgcolor="rgb(17,17,30)",
        plot_bgcolor="rgb(25,25,45)",
        font=dict(color="white"),
        height=500,
        width=1400,
        margin=dict(l=60, r=20, t=80, b=60),
    )

    fig.write_html(output_path)
    print(f"Saved visibility heatmap to: {output_path}")


# ────────────────────────────────────────────────────────────────
# 11. CLI
# ────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Compute per-frame tile FOV visibility using actual point cloud data."
    )
    parser.add_argument(
        "--csv",
        default=str(FOV_TRACES_DIR / "P02" / "loop_1.csv"),
        help="Path to participant CSV.",
    )
    parser.add_argument(
        "--subsample", type=int, default=5,
        help="Point cloud subsample factor (default: 5, keep 1-in-N points).",
    )
    parser.add_argument(
        "--out-csv", default=None,
        help="Output CSV path (default: fov_proportions_<participant>.csv).",
    )
    parser.add_argument(
        "--out-html", default=None,
        help="Output HTML heatmap path (default: fov_proportions_<participant>.html).",
    )
    args = parser.parse_args()

    df = pd.read_csv(args.csv)
    participant = os.path.basename(os.path.dirname(args.csv))

    print(f"Processing {participant} — {len(df)} frames, {NUM_SEGMENTS} segments")
    print(f"FOV: {np.rad2deg(FOV_H):.0f}° × {np.rad2deg(FOV_V):.0f}°")
    print(f"Point cloud subsample: 1/{args.subsample}")
    print(f"Method: point-based FOV proportions (matches base.py)")
    print()

    proportions = compute_per_frame_proportions(df, subsample=args.subsample)
    print_results(df, proportions)

    csv_out = args.out_csv or f"fov_proportions_{participant}.csv"
    save_csv(df, proportions, csv_out)

    html_out = args.out_html or f"fov_proportions_{participant}.html"
    create_heatmap(df, proportions, html_out)


if __name__ == "__main__":
    main()
