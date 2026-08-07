"""
Visualize the 3D path a user traverses while viewing the Longdress point cloud.

Produces an interactive Plotly dashboard showing:
  - The actual point cloud rendered with original RGB colours (downsampled)
  - Per-tile bounding-box wireframes with labels
  - The HMD trajectory coloured by time
  - Gaze-direction cones sampled every N frames
  - Distance to object centre over time
  - Distance to nearest tile surface over time
  - Per-tile distance heatmap
"""

import os
import glob
import json
import argparse

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from scipy.spatial.transform import Rotation as R

# ────────────────────────────────────────────────────────────────
# 1. Tile geometry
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
FRAME_ID = "1051"  # first available PLY frame (=vox10_1051)

SCALE = 1.8 / 1003
VOXEL_CENTER_X = 281
VOXEL_BASE_Y = 9
VOXEL_CENTER_Z = 170
WORLD_CENTER_X = 0.484
WORLD_CENTER_Z = 0.285


def voxel_to_world(vx, vy, vz):
    wx = (vx - VOXEL_CENTER_X) * SCALE + WORLD_CENTER_X
    wy = (vy - VOXEL_BASE_Y) * SCALE
    wz = (vz - VOXEL_CENTER_Z) * SCALE + WORLD_CENTER_Z
    return wx, wy, wz


def voxel_to_world_arr(pts):
    """Convert (N,3) voxel coords to world coords."""
    out = np.empty_like(pts, dtype=float)
    out[:, 0] = (pts[:, 0] - VOXEL_CENTER_X) * SCALE + WORLD_CENTER_X
    out[:, 1] = (pts[:, 1] - VOXEL_BASE_Y) * SCALE
    out[:, 2] = (pts[:, 2] - VOXEL_CENTER_Z) * SCALE + WORLD_CENTER_Z
    return out


FRAMES_PER_SEGMENT = 30
NUM_SEGMENTS = 10


def load_tile_bounds_world(segment=1):
    """Load tile boundaries from JSON for a given segment (1-10) and convert to world coords."""
    with open(TILE_BOUNDS_JSON) as f:
        data = json.load(f)
    frame_bounds = data[str(segment)]
    tb = {}
    for t in frame_bounds:
        tid = t["id"]
        bmin = np.array(voxel_to_world(t["xmin"], t["ymin"], t["zmin"]))
        bmax = np.array(voxel_to_world(t["xmax"], t["ymax"], t["zmax"]))
        tb[str(tid)] = {"min": bmin, "max": bmax}
    return tb


def load_all_segment_bounds():
    """Load tile boundaries for all 10 segments. Returns dict: seg_idx (1-10) → tile_bounds."""
    with open(TILE_BOUNDS_JSON) as f:
        data = json.load(f)
    all_seg = {}
    for seg in range(1, NUM_SEGMENTS + 1):
        tb = {}
        for t in data[str(seg)]:
            tid = t["id"]
            bmin = np.array(voxel_to_world(t["xmin"], t["ymin"], t["zmin"]))
            bmax = np.array(voxel_to_world(t["xmax"], t["ymax"], t["zmax"]))
            tb[str(tid)] = {"min": bmin, "max": bmax}
        all_seg[seg] = tb
    return all_seg


def frame_to_segment(frame_num):
    """Map a CSV frame number (0-299) to a segment index (1-10)."""
    return min(frame_num // FRAMES_PER_SEGMENT + 1, NUM_SEGMENTS)


def get_object_center(segment=1):
    """Get the object centre for a given segment."""
    tb = load_tile_bounds_world(segment)
    all_min = np.min([tb[t]["min"] for t in tb], axis=0)
    all_max = np.max([tb[t]["max"] for t in tb], axis=0)
    return (all_min + all_max) / 2


def get_per_frame_object_centers(n_frames=300):
    """Return (N,3) array of object centres, one per frame, using per-segment bounds."""
    all_seg = load_all_segment_bounds()
    centers = np.zeros((n_frames, 3))
    for f in range(n_frames):
        seg = frame_to_segment(f)
        tb = all_seg[seg]
        all_min = np.min([tb[t]["min"] for t in tb], axis=0)
        all_max = np.max([tb[t]["max"] for t in tb], axis=0)
        centers[f] = (all_min + all_max) / 2
    return centers


# ────────────────────────────────────────────────────────────────
# 2. Load point cloud from PLY files
# ────────────────────────────────────────────────────────────────
def load_ply_ascii(filepath, subsample=1):
    """Load an ASCII PLY file, returning (positions, colours) arrays.
    subsample: keep every Nth point."""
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
        return np.empty((0, 3)), np.empty((0, 3), dtype=np.uint8)

    # Read data lines
    positions = []
    colours = []
    with open(filepath) as f:
        for _ in range(header_lines):
            next(f)
        for i, line in enumerate(f):
            if i >= n_verts:
                break
            if i % subsample != 0:
                continue
            parts = line.split()
            positions.append([float(parts[0]), float(parts[1]), float(parts[2])])
            colours.append([int(parts[3]), int(parts[4]), int(parts[5])])

    return np.array(positions), np.array(colours, dtype=np.uint8)


def load_all_tiles(subsample=20):
    """Load all 16 tiles for one frame, return world-coord positions + RGB."""
    all_pos = []
    all_rgb = []
    all_tid = []

    for tid in range(16):
        ply_path = os.path.join(PLY_BASE, f"tile_{tid}",
                                f"longdress_vox10_{FRAME_ID}.ply")
        if not os.path.exists(ply_path):
            continue
        pos_v, rgb = load_ply_ascii(ply_path, subsample=subsample)
        if len(pos_v) == 0:
            continue
        pos_w = voxel_to_world_arr(pos_v)
        all_pos.append(pos_w)
        all_rgb.append(rgb)
        all_tid.append(np.full(len(pos_w), tid))

    return (np.concatenate(all_pos),
            np.concatenate(all_rgb),
            np.concatenate(all_tid).astype(int))


# ────────────────────────────────────────────────────────────────
# 3. Distance helpers
# ────────────────────────────────────────────────────────────────
def dist_point_to_aabb(point, bmin, bmax):
    clamped = np.clip(point, bmin, bmax)
    return np.linalg.norm(point - clamped)


def compute_distances(df):
    """Compute per-frame distances using per-segment tile boundaries.
    The object moves across segments, so each frame uses its segment's bounds."""
    all_seg_bounds = load_all_segment_bounds()
    positions = df[["HMDPX", "HMDPY", "HMDPZ"]].values
    frames = df["FrameNumber"].values
    n_frames = len(df)
    n_tiles = 16

    # Per-frame object centre
    obj_centers = get_per_frame_object_centers(max(frames) + 1)
    frame_centers = obj_centers[frames]  # (N, 3)
    dist_to_center = np.linalg.norm(positions - frame_centers, axis=1)

    # Per-frame, per-tile distance using correct segment bounds
    dist_per_tile = np.zeros((n_frames, n_tiles))
    for i in range(n_frames):
        seg = frame_to_segment(frames[i])
        tb = all_seg_bounds[seg]
        pos = positions[i]
        for t in range(n_tiles):
            dist_per_tile[i, t] = dist_point_to_aabb(
                pos, tb[str(t)]["min"], tb[str(t)]["max"]
            )

    dist_to_nearest = dist_per_tile.min(axis=1)
    return dist_to_center, dist_to_nearest, dist_per_tile, frame_centers


# ────────────────────────────────────────────────────────────────
# 4. Wireframe box trace
# ────────────────────────────────────────────────────────────────
# Distinct hues for tiles so they stand out
TILE_COLORS_16 = [
    "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728",
    "#9467bd", "#8c564b", "#e377c2", "#7f7f7f",
    "#bcbd22", "#17becf", "#aec7e8", "#ffbb78",
    "#98df8a", "#ff9896", "#c5b0d5", "#c49c94",
]


def box_wireframe_trace(bmin, bmax, color, name="", width=2.5, show_legend=True):
    x0, y0, z0 = bmin
    x1, y1, z1 = bmax
    edges = [
        (x0,y0,z0),(x1,y0,z0),None, (x1,y0,z0),(x1,y0,z1),None,
        (x1,y0,z1),(x0,y0,z1),None, (x0,y0,z1),(x0,y0,z0),None,
        (x0,y1,z0),(x1,y1,z0),None, (x1,y1,z0),(x1,y1,z1),None,
        (x1,y1,z1),(x0,y1,z1),None, (x0,y1,z1),(x0,y1,z0),None,
        (x0,y0,z0),(x0,y1,z0),None, (x1,y0,z0),(x1,y1,z0),None,
        (x1,y0,z1),(x1,y1,z1),None, (x0,y0,z1),(x0,y1,z1),None,
    ]
    xs, ys, zs = [], [], []
    for e in edges:
        if e is None:
            xs.append(None); ys.append(None); zs.append(None)
        else:
            xs.append(e[0]); ys.append(e[1]); zs.append(e[2])
    return go.Scatter3d(
        x=xs, y=ys, z=zs, mode="lines",
        line=dict(color=color, width=width),
        name=name, showlegend=show_legend,
        hoverinfo="name",
    )


# ────────────────────────────────────────────────────────────────
# 5. Gaze direction
# ────────────────────────────────────────────────────────────────
def euler_to_forward(rx, ry, rz):
    # Use ZYX order to match Unity: Yaw (around Y), Pitch (X), Roll (Z)
    r = R.from_euler("ZYX", [rz, ry, rx], degrees=True)
    return r.apply([0, 0, 1])


# ────────────────────────────────────────────────────────────────
# 6. Build dashboard
# ────────────────────────────────────────────────────────────────
def build_figure(csv_path, gaze_every=15, arrow_len=0.25, subsample=20):
    df = pd.read_csv(csv_path)
    tile_bounds = load_tile_bounds_world(segment=1)  # segment 1 for initial 3D display
    frames = df["FrameNumber"].values
    positions = df[["HMDPX", "HMDPY", "HMDPZ"]].values
    participant = os.path.basename(os.path.dirname(csv_path))

    dist_to_center, dist_to_nearest, dist_per_tile, frame_centers = compute_distances(df)

    # --- Load point cloud ---
    print(f"Loading point cloud (subsample=1/{subsample}) …")
    pc_pos, pc_rgb, pc_tid = load_all_tiles(subsample=subsample)
    print(f"  Loaded {len(pc_pos)} points across 16 tiles.")

    # ── Subplots ──
    fig = make_subplots(
        rows=3, cols=2,
        specs=[
            [{"type": "scene", "rowspan": 2, "colspan": 1}, {"type": "xy"}],
            [None,                                            {"type": "xy"}],
            [{"type": "xy", "colspan": 2},                    None],
        ],
        subplot_titles=[
            f"3D View — {participant}",
            "Distance to Object Centre",
            "Distance to Nearest Tile Surface",
            "Per-Tile Distance Heatmap",
        ],
        vertical_spacing=0.08,
        horizontal_spacing=0.08,
    )

    # ═══════════════════════════════════════════════════════
    # A.  Point cloud (rendered with original RGB)
    # ═══════════════════════════════════════════════════════
    pc_color_strs = [f"rgb({r},{g},{b})" for r, g, b in pc_rgb]
    fig.add_trace(go.Scatter3d(
        x=pc_pos[:, 0], y=pc_pos[:, 1], z=pc_pos[:, 2],
        mode="markers",
        marker=dict(size=1.5, color=pc_color_strs, opacity=0.7),
        name="Point cloud",
        hovertemplate="Tile %{text}<br>X=%{x:.3f} Y=%{y:.3f} Z=%{z:.3f}<extra></extra>",
        text=[str(t) for t in pc_tid],
    ), row=1, col=1)

    # ═══════════════════════════════════════════════════════
    # B.  Tile bounding-box wireframes with labels
    # ═══════════════════════════════════════════════════════
    for tid_int in range(16):
        tid = str(tid_int)
        b = tile_bounds[tid]
        color = TILE_COLORS_16[tid_int]
        fig.add_trace(box_wireframe_trace(
            b["min"], b["max"],
            color=color,
            name=f"Tile {tid}",
            width=2,
            show_legend=True,
        ), row=1, col=1)

        # Tile label at box centre
        cx = (b["min"][0] + b["max"][0]) / 2
        cy = (b["min"][1] + b["max"][1]) / 2
        cz = (b["min"][2] + b["max"][2]) / 2
        fig.add_trace(go.Scatter3d(
            x=[cx], y=[cy], z=[cz],
            mode="text",
            text=[f"T{tid}"],
            textfont=dict(size=9, color=color),
            showlegend=False,
            hoverinfo="skip",
        ), row=1, col=1)

    # ═══════════════════════════════════════════════════════
    # C.  Overall object bounding box (thick white, segment 1)
    # ═══════════════════════════════════════════════════════
    all_min = np.min([tile_bounds[str(t)]["min"] for t in range(16)], axis=0)
    all_max = np.max([tile_bounds[str(t)]["max"] for t in range(16)], axis=0)
    fig.add_trace(box_wireframe_trace(
        all_min, all_max,
        color="rgba(255,255,255,0.7)",
        name="Object bbox (seg 1)",
        width=3.5,
        show_legend=True,
    ), row=1, col=1)

    # Object centre path across all 10 segments (showing how the object moves)
    seg_centers = np.array([get_object_center(s) for s in range(1, NUM_SEGMENTS + 1)])

    # Thick bright line connecting centres
    fig.add_trace(go.Scatter3d(
        x=seg_centers[:, 0], y=seg_centers[:, 1], z=seg_centers[:, 2],
        mode="lines+markers",
        line=dict(color="#ff2222", width=8),
        marker=dict(
            size=8,
            color=list(range(1, NUM_SEGMENTS + 1)),
            colorscale="Hot",
            symbol="diamond",
            line=dict(color="white", width=1),
            colorbar=dict(title="Segment", x=1.12, len=0.35, y=0.75),
            showscale=True,
        ),
        name="Object centre path",
        hovertemplate="Segment %{text}<br>Centre: (%{x:.3f}, %{y:.3f}, %{z:.3f})<extra></extra>",
        text=[f"S{s}" for s in range(1, NUM_SEGMENTS + 1)],
    ), row=1, col=1)

    # Segment labels (separate trace so text is always visible above markers)
    fig.add_trace(go.Scatter3d(
        x=seg_centers[:, 0],
        y=seg_centers[:, 1] + 0.03,  # offset up slightly
        z=seg_centers[:, 2],
        mode="text",
        text=[f"Seg {s}" for s in range(1, NUM_SEGMENTS + 1)],
        textfont=dict(color="#ffee00", size=12, family="Arial Black"),
        textposition="top center",
        showlegend=False,
        hoverinfo="skip",
    ), row=1, col=1)

    # Start/End of object centre path
    fig.add_trace(go.Scatter3d(
        x=[seg_centers[0, 0]], y=[seg_centers[0, 1]], z=[seg_centers[0, 2]],
        mode="markers+text",
        marker=dict(size=12, color="#00ff88", symbol="diamond",
                    line=dict(color="white", width=2)),
        text=["OBJ START"], textposition="bottom center",
        textfont=dict(color="#00ff88", size=11, family="Arial Black"),
        name="Obj centre start", hoverinfo="name",
        showlegend=False,
    ), row=1, col=1)
    fig.add_trace(go.Scatter3d(
        x=[seg_centers[-1, 0]], y=[seg_centers[-1, 1]], z=[seg_centers[-1, 2]],
        mode="markers+text",
        marker=dict(size=12, color="#ff4444", symbol="diamond",
                    line=dict(color="white", width=2)),
        text=["OBJ END"], textposition="bottom center",
        textfont=dict(color="#ff4444", size=11, family="Arial Black"),
        name="Obj centre end", hoverinfo="name",
        showlegend=False,
    ), row=1, col=1)

    # ═══════════════════════════════════════════════════════
    # D.  HMD trajectory
    # ═══════════════════════════════════════════════════════
    fig.add_trace(go.Scatter3d(
        x=positions[:, 0], y=positions[:, 1], z=positions[:, 2],
        mode="lines+markers",
        marker=dict(size=3, color=frames, colorscale="Plasma",
                    colorbar=dict(title="Frame", x=-0.05, len=0.4, y=0.75),
                    showscale=True),
        line=dict(color=frames, colorscale="Plasma", width=5),
        text=[f"Frame {f}<br>X={p[0]:.3f} Y={p[1]:.3f} Z={p[2]:.3f}"
              f"<br>Dist to centre: {d:.3f} m"
              for f, p, d in zip(frames, positions, dist_to_center)],
        hoverinfo="text",
        name="HMD path",
    ), row=1, col=1)

    # Start / End
    fig.add_trace(go.Scatter3d(
        x=[positions[0, 0]], y=[positions[0, 1]], z=[positions[0, 2]],
        mode="markers+text",
        marker=dict(size=8, color="#00ff88", symbol="diamond"),
        text=["START"], textposition="top center",
        textfont=dict(color="#00ff88", size=12),
        name="Start", hoverinfo="name",
    ), row=1, col=1)
    fig.add_trace(go.Scatter3d(
        x=[positions[-1, 0]], y=[positions[-1, 1]], z=[positions[-1, 2]],
        mode="markers+text",
        marker=dict(size=8, color="#ff4444", symbol="diamond"),
        text=["END"], textposition="top center",
        textfont=dict(color="#ff4444", size=12),
        name="End", hoverinfo="name",
    ), row=1, col=1)

    # ═══════════════════════════════════════════════════════
    # E.  Gaze arrows
    # ═══════════════════════════════════════════════════════
    sample_idx = np.arange(0, len(df), gaze_every)
    for i in sample_idx:
        rd = df.iloc[i]
        pos = np.array([rd["HMDPX"], rd["HMDPY"], rd["HMDPZ"]])
        fwd = euler_to_forward(rd["HMDRX"], rd["HMDRY"], rd["HMDRZ"])
        tip = pos + fwd * arrow_len
        fig.add_trace(go.Scatter3d(
            x=[pos[0], tip[0]], y=[pos[1], tip[1]], z=[pos[2], tip[2]],
            mode="lines",
            line=dict(color="rgba(255,200,50,0.55)", width=2),
            showlegend=False, hoverinfo="skip",
        ), row=1, col=1)

    cone_pos = positions[sample_idx]
    cone_fwd = np.array([
        euler_to_forward(df.iloc[i]["HMDRX"], df.iloc[i]["HMDRY"], df.iloc[i]["HMDRZ"])
        for i in sample_idx
    ])
    fig.add_trace(go.Cone(
        x=cone_pos[:, 0] + cone_fwd[:, 0] * arrow_len,
        y=cone_pos[:, 1] + cone_fwd[:, 1] * arrow_len,
        z=cone_pos[:, 2] + cone_fwd[:, 2] * arrow_len,
        u=cone_fwd[:, 0], v=cone_fwd[:, 1], w=cone_fwd[:, 2],
        sizemode="absolute", sizeref=0.05, anchor="tail",
        colorscale=[[0, "rgba(255,200,50,0.8)"], [1, "rgba(255,200,50,0.8)"]],
        showscale=False, name="Gaze direction", hoverinfo="name",
    ), row=1, col=1)

    # ═══════════════════════════════════════════════════════
    # F.  Distance to object centre (row=1, col=2)
    # ═══════════════════════════════════════════════════════
    fig.add_trace(go.Scatter(
        x=frames, y=dist_to_center,
        mode="lines",
        line=dict(color="#42d4f4", width=2),
        fill="tozeroy", fillcolor="rgba(66,212,244,0.12)",
        name="Dist to centre",
        hovertemplate="Frame %{x}<br>Distance: %{y:.3f} m<extra></extra>",
    ), row=1, col=2)

    mean_d = dist_to_center.mean()
    fig.add_trace(go.Scatter(
        x=[frames[0], frames[-1]], y=[mean_d, mean_d],
        mode="lines+text",
        line=dict(color="rgba(255,255,255,0.5)", dash="dash", width=1),
        text=[f"Mean: {mean_d:.2f} m", ""],
        textposition="top right",
        textfont=dict(color="white", size=10),
        showlegend=False, hoverinfo="skip",
    ), row=1, col=2)

    # ═══════════════════════════════════════════════════════
    # G.  Distance to nearest tile (row=2, col=2)
    # ═══════════════════════════════════════════════════════
    fig.add_trace(go.Scatter(
        x=frames, y=dist_to_nearest,
        mode="lines",
        line=dict(color="#f58231", width=2),
        fill="tozeroy", fillcolor="rgba(245,130,49,0.12)",
        name="Dist to nearest tile",
        hovertemplate="Frame %{x}<br>Nearest tile: %{y:.3f} m<extra></extra>",
    ), row=2, col=2)

    mean_n = dist_to_nearest.mean()
    fig.add_trace(go.Scatter(
        x=[frames[0], frames[-1]], y=[mean_n, mean_n],
        mode="lines+text",
        line=dict(color="rgba(255,255,255,0.5)", dash="dash", width=1),
        text=[f"Mean: {mean_n:.2f} m", ""],
        textposition="top right",
        textfont=dict(color="white", size=10),
        showlegend=False, hoverinfo="skip",
    ), row=2, col=2)

    # ═══════════════════════════════════════════════════════
    # H.  Per-tile distance heatmap (row=3, col=1 → colspan=2)
    # ═══════════════════════════════════════════════════════
    fig.add_trace(go.Heatmap(
        z=dist_per_tile.T,
        x=frames,
        y=[f"Tile {i}" for i in range(16)],
        colorscale="Viridis_r",
        colorbar=dict(title="Dist (m)", x=1.02, len=0.25, y=0.12),
        hovertemplate="Frame %{x}<br>%{y}<br>Distance: %{z:.3f} m<extra></extra>",
        name="Per-tile dist",
    ), row=3, col=1)

    # ═══════════════════════════════════════════════════════
    # Layout
    # ═══════════════════════════════════════════════════════
    fig.update_layout(
        height=1200,
        width=1500,
        title=dict(
            text=f"User Path & Distance Analysis — {participant} (Longdress)",
            font=dict(size=22, color="white"),
        ),
        paper_bgcolor="rgb(17,17,30)",
        plot_bgcolor="rgb(25,25,45)",
        font=dict(color="white"),
        legend=dict(
            font=dict(color="white", size=9),
            bgcolor="rgba(0,0,0,0.6)",
            x=0.0, y=0.5,
            itemsizing="constant",
        ),
        margin=dict(l=60, r=60, t=80, b=40),
    )

    fig.update_scenes(
        xaxis_title="X (m)", yaxis_title="Y (m)", zaxis_title="Z (m)",
        aspectmode="data",
        bgcolor="rgb(17,17,30)",
        xaxis=dict(gridcolor="rgba(255,255,255,0.08)", color="white"),
        yaxis=dict(gridcolor="rgba(255,255,255,0.08)", color="white"),
        zaxis=dict(gridcolor="rgba(255,255,255,0.08)", color="white"),
    )

    for ax_num in ["2", "3"]:
        fig.update_layout(**{
            f"xaxis{ax_num}": dict(gridcolor="rgba(255,255,255,0.08)",
                                   color="white", title="Frame"),
            f"yaxis{ax_num}": dict(gridcolor="rgba(255,255,255,0.08)",
                                   color="white", title="Distance (m)"),
        })
    fig.update_layout(
        xaxis4=dict(gridcolor="rgba(255,255,255,0.08)", color="white", title="Frame"),
        yaxis4=dict(gridcolor="rgba(255,255,255,0.08)", color="white", title="Tile"),
    )

    for ann in fig.layout.annotations:
        ann.font.color = "white"

    return fig


# ────────────────────────────────────────────────────────────────
# 7. All-participants overlay
# ────────────────────────────────────────────────────────────────
def build_all_participants(gaze_every=15, arrow_len=0.25, subsample=30):
    base_dir = str(FOV_TRACES_DIR)
    tile_bounds = load_tile_bounds_world()

    fig = go.Figure()

    # Point cloud (heavier subsample for performance)
    print(f"Loading point cloud (subsample=1/{subsample}) …")
    pc_pos, pc_rgb, pc_tid = load_all_tiles(subsample=subsample)
    print(f"  Loaded {len(pc_pos)} points.")
    pc_color_strs = [f"rgb({r},{g},{b})" for r, g, b in pc_rgb]
    fig.add_trace(go.Scatter3d(
        x=pc_pos[:, 0], y=pc_pos[:, 1], z=pc_pos[:, 2],
        mode="markers",
        marker=dict(size=1.2, color=pc_color_strs, opacity=0.5),
        name="Point cloud",
        hoverinfo="skip",
    ))

    # Tile wireframes
    for tid_int in range(16):
        tid = str(tid_int)
        b = tile_bounds[tid]
        fig.add_trace(box_wireframe_trace(
            b["min"], b["max"],
            color=TILE_COLORS_16[tid_int],
            name=f"Tile {tid}",
            width=2,
        ))

    # Object bbox
    all_min = np.min([tile_bounds[str(t)]["min"] for t in range(16)], axis=0)
    all_max = np.max([tile_bounds[str(t)]["max"] for t in range(16)], axis=0)
    fig.add_trace(box_wireframe_trace(
        all_min, all_max,
        color="rgba(255,255,255,0.6)", name="Object bbox", width=3,
    ))

    # Paths
    path_colors = [
        "#e6194b", "#3cb44b", "#ffe119", "#4363d8", "#f58231",
        "#911eb4", "#42d4f4", "#f032e6", "#bfef45", "#fabed4",
        "#469990", "#dcbeff", "#9A6324", "#fffac8", "#800000",
        "#aaffc3", "#808000", "#ffd8b1", "#000075", "#a9a9a9",
    ]
    csvs = sorted(glob.glob(os.path.join(base_dir, "P*/loop_1.csv")))
    for idx, csv_path in enumerate(csvs):
        df_p = pd.read_csv(csv_path)
        pos = df_p[["HMDPX", "HMDPY", "HMDPZ"]].values
        pname = os.path.basename(os.path.dirname(csv_path))
        c = path_colors[idx % len(path_colors)]
        fig.add_trace(go.Scatter3d(
            x=pos[:, 0], y=pos[:, 1], z=pos[:, 2],
            mode="lines", line=dict(color=c, width=3),
            name=pname, hoverinfo="name",
        ))

    fig.update_layout(
        title=dict(text="All Participants — Traversal Paths (Longdress)",
                   font=dict(size=20, color="white")),
        scene=dict(
            xaxis_title="X (m)", yaxis_title="Y (m)", zaxis_title="Z (m)",
            aspectmode="data", bgcolor="rgb(17,17,30)",
            xaxis=dict(gridcolor="rgba(255,255,255,0.08)", color="white"),
            yaxis=dict(gridcolor="rgba(255,255,255,0.08)", color="white"),
            zaxis=dict(gridcolor="rgba(255,255,255,0.08)", color="white"),
        ),
        paper_bgcolor="rgb(17,17,30)",
        legend=dict(font=dict(color="white", size=9), bgcolor="rgba(0,0,0,0.5)"),
        margin=dict(l=0, r=0, t=50, b=0),
    )
    return fig


# ────────────────────────────────────────────────────────────────
# 8. CLI
# ────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Visualize the 3D path a user takes around the Longdress point cloud, "
                    "with distance-over-time analysis."
    )
    parser.add_argument(
        "--csv",
        default=str(FOV_TRACES_DIR / "P02" / "loop_1.csv"),
        help="Path to a single participant CSV.",
    )
    parser.add_argument("--all", action="store_true",
                        help="Overlay all 40 participants on one plot.")
    parser.add_argument("--gaze-every", type=int, default=15,
                        help="Show a gaze arrow every N frames (default: 15).")
    parser.add_argument("--arrow-len", type=float, default=0.25,
                        help="Length of gaze arrows in metres (default: 0.25).")
    parser.add_argument("--subsample", type=int, default=20,
                        help="Point cloud subsample factor (default: 20, keep 1-in-N points).")
    parser.add_argument("--out", default=None,
                        help="Save to HTML file instead of opening in browser.")
    args = parser.parse_args()

    if args.all:
        fig = build_all_participants(args.gaze_every, args.arrow_len, args.subsample)
    else:
        fig = build_figure(args.csv, args.gaze_every, args.arrow_len, args.subsample)

    if args.out:
        fig.write_html(args.out)
        print(f"Saved to {args.out}")
    else:
        fig.show()


if __name__ == "__main__":
    main()
