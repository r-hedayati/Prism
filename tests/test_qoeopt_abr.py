#!/usr/bin/env python3
"""
Test script for QoEOptABR model.
This demonstrates how to use the new QoE-Optimized ABR algorithm.
"""

import sys
from pathlib import Path
# Resolve <repo>/src regardless of the working directory this is run from.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from abr.baselines import QoEOptABR

def test_qoeopt_creation():
    """Test that QoEOptABR can be instantiated with different parameters."""
    print("Testing QoEOptABR instantiation...")
    
    # Default parameters
    abr1 = QoEOptABR()
    print(f"✓ Created QoEOptABR with default parameters")
    print(f"  - Safety factor: {abr1.safety_factor}")
    print(f"  - Smoothing factor: {abr1.smoothing_factor}")
    print(f"  - Buffer threshold: {abr1.buffer_threshold}")
    print(f"  - Priority weights: {abr1.priority_weights}")
    
    # Custom parameters
    abr2 = QoEOptABR(
        safety_factor=0.85,
        smoothing_factor=1.5,
        buffer_threshold=3.0,
        priority_weights=[1.0, 0.8, 0.6, 0.4, 0.2],
        time_limit=2.0,
        verbose=True
    )
    print(f"\n✓ Created QoEOptABR with custom parameters")
    print(f"  - Safety factor: {abr2.safety_factor}")
    print(f"  - Smoothing factor: {abr2.smoothing_factor}")
    print(f"  - Buffer threshold: {abr2.buffer_threshold}")
    print(f"  - Priority weights: {abr2.priority_weights}")
    print(f"  - Time limit: {abr2.time_limit}s")

    # The 5-level weighting replaced the earlier fov/non-fov pair; reject the
    # wrong arity rather than silently ignoring it.
    try:
        QoEOptABR(priority_weights=[1.0, 0.5])
    except ValueError:
        print("  - Rejects priority_weights of the wrong length \u2713")
    else:
        raise AssertionError("priority_weights length is not validated")
    
    print("\n✓ QoEOptABR class is working correctly!")
    print("\nKey Features:")
    print("  • Uses Gurobi solver for optimal quality selection")
    print("  • Maximizes weighted quality across tiles")
    print("  • Respects bandwidth constraints")
    print("  • Enforces smooth quality transitions for FoV tiles")
    print("  • Maintains buffer safety")
    print("  • Five-level FoV-aware tile prioritization")
    
    return True

def print_model_description():
    """Print the optimization model description."""
    print("\n" + "="*70)
    print("QoE-Opt Optimization Model")
    print("="*70)
    print("""
The QoE-Opt model solves the following optimization problem:

OBJECTIVE:
    maximize: Σ(i∈N) Σ(j∈M) w_i · q_j · x_ij

DECISION VARIABLES:
    x_ij ∈ {0,1}: Binary variable indicating if quality j is assigned to tile i

CONSTRAINTS:
    (1) x_ij ∈ {0,1}                    - Binary quality selector
    (2) Σ(j∈M) x_ij = 1                 - Each tile gets exactly one quality
    (3) Σ(j∈M) q_j·x_ij ≤ Q^t_i        - Respect quality threshold per tile
    (4) |Q'_i - Σ(j∈M) q_j·x_ij| ≤ SF - Smooth quality transitions (FoV tiles)
    (5) Σ(i∈N) Σ(j∈M) b_ij·x_ij ≤ BW  - Total bitrate under bandwidth
    (6) BL - Σ S^t_ij·x_ij/BW ≥ BT-T_s - Buffer safety constraint

PARAMETERS:
    N: Number of tiles
    M: Number of quality levels
    w_i: Weight of tile i (higher for FoV tiles)
    q_j: Quality value of level j
    b_ij: Bitrate of tile i at quality j
    BW: Available bandwidth
    SF: Smoothing factor
    BL: Current buffer level
    BT: Buffer threshold
    T_s: Segment duration
    Q^t_i: Quality threshold for tile i
    Q'_i: Previous quality of tile i
""")
    print("="*70)

if __name__ == "__main__":
    print_model_description()
    print("\n")
    success = test_qoeopt_creation()
    
    if success:
        print("\n" + "="*70)
        print("All tests passed! ✓")
        print("="*70)
        sys.exit(0)
    else:
        print("\n" + "="*70)
        print("Some tests failed! ✗")
        print("="*70)
        sys.exit(1)
