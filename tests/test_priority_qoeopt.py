#!/usr/bin/env python3
"""
Test script for QoEOptABR with 5 priority levels.

This script demonstrates how tiles are assigned to 5 different priority groups
based on their FoV fraction, and how each group receives different weights
in the optimization objective.
"""

import sys
from pathlib import Path
# Resolve <repo>/src regardless of the working directory this is run from.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from abr.baselines import QoEOptABR


def test_priority_assignment():
    """Test the priority assignment logic with a simple example."""
    
    # Create ABR with default priority weights: [1.0, 0.9, 0.7, 0.5, 0.3]
    abr = QoEOptABR(
        safety_factor=0.9,
        smoothing_factor=2.0,
        buffer_threshold=2.0,
        priority_weights=[1.0, 0.9, 0.7, 0.5, 0.3],  # Default
        time_limit=1.0,
        verbose=False
    )
    
    print("=" * 70)
    print("Testing QoEOptABR with 5 Priority Levels")
    print("=" * 70)
    print()
    
    # Simulate 9 tiles with different FoV fractions
    tile_groups = {
        'tile_1': None,  # Will use mock data
        'tile_2': None,
        'tile_3': None,
        'tile_4': None,
        'tile_5': None,
        'tile_6': None,
        'tile_7': None,
        'tile_8': None,
        'tile_9': None,
    }
    
    # Simulate FoV fractions for each tile
    proportions = {
        'tile_1': 0.95,  # Strong FoV presence
        'tile_2': 0.85,  # Strong FoV presence
        'tile_3': 0.65,  # Good FoV presence
        'tile_4': 0.55,  # Good FoV presence
        'tile_5': 0.48,  # Partial FoV presence
        'tile_6': 0.25,  # Partial FoV presence
        'tile_7': 0.15,  # Marginal FoV presence
        'tile_8': 0.05,  # Marginal FoV presence
        'tile_9': 0.0,   # No FoV presence
    }
    
    # Test priority assignment
    priorities = abr._assign_tile_priorities(tile_groups, proportions)
    
    print("Tile Priority Assignment:")
    print("-" * 70)
    print(f"{'Tile ID':<12} {'FoV Fraction':<15} {'Priority':<10} {'Weight':<10}")
    print("-" * 70)
    
    # Sort by FoV fraction for display
    sorted_tiles = sorted(proportions.items(), key=lambda x: x[1], reverse=True)
    
    for tile_id, fov_frac in sorted_tiles:
        priority = priorities[tile_id]
        weight = abr.priority_weights[priority]
        print(f"{tile_id:<12} {fov_frac:<15.2f} {priority:<10} {weight:<10.1f}")
    
    print()
    print("Priority Level Descriptions:")
    print("-" * 70)
    print("Priority 0: Highest (FoV > 0.8) - Strong FoV presence")
    print("Priority 1: High (0.5 < FoV ≤ 0.8) - Good FoV presence")
    print("Priority 2: Medium (0.2 < FoV ≤ 0.5) - Partial FoV presence")
    print("Priority 3: Low (0 < FoV ≤ 0.2) - Marginal FoV presence")
    print("Priority 4: Lowest (FoV = 0) - No FoV presence")
    print()
    
    # Show quality thresholds
    print("Quality Thresholds Based on Priority:")
    print("-" * 70)
    print("Priority 0-1: No limit (can select highest quality)")
    print("Priority 2: 70% of max quality")
    print("Priority 3: 50% of max quality")
    print("Priority 4: 30% of max quality")
    print()


def test_custom_weights():
    """Test with custom priority weights."""
    
    print("=" * 70)
    print("Testing Custom Priority Weights")
    print("=" * 70)
    print()
    
    # Create ABR with custom weights - more aggressive differentiation
    custom_weights = [1.0, 0.8, 0.5, 0.2, 0.05]
    
    abr = QoEOptABR(
        priority_weights=custom_weights,
        verbose=False
    )
    
    print(f"Custom Priority Weights: {custom_weights}")
    print()
    print("This configuration gives:")
    print("  - Priority 0 (FoV center): Weight 1.0 (100%)")
    print("  - Priority 1 (Near FoV): Weight 0.8 (80%)")
    print("  - Priority 2 (FoV edge): Weight 0.5 (50%)")
    print("  - Priority 3 (Near FoV): Weight 0.2 (20%)")
    print("  - Priority 4 (Far from FoV): Weight 0.05 (5%)")
    print()
    print("More aggressive differentiation focuses resources on FoV center.")
    print()


def test_uniform_weights():
    """Test with uniform weights (no prioritization)."""
    
    print("=" * 70)
    print("Testing Uniform Priority Weights (No Prioritization)")
    print("=" * 70)
    print()
    
    # Create ABR with uniform weights - no differentiation
    uniform_weights = [1.0, 1.0, 1.0, 1.0, 1.0]
    
    abr = QoEOptABR(
        priority_weights=uniform_weights,
        verbose=False
    )
    
    print(f"Uniform Priority Weights: {uniform_weights}")
    print()
    print("All tiles receive equal weight regardless of FoV position.")
    print("Useful for testing or when FoV prediction is unreliable.")
    print()


def main():
    """Run all tests."""
    
    try:
        test_priority_assignment()
        test_custom_weights()
        test_uniform_weights()
        
        print("=" * 70)
        print("Summary")
        print("=" * 70)
        print()
        print("The 5-priority system provides fine-grained control over")
        print("tile quality allocation based on FoV position:")
        print()
        print("1. Tiles are automatically assigned priorities based on FoV fraction")
        print("2. Each priority level has a configurable weight")
        print("3. Weights affect both objective function and quality thresholds")
        print("4. Default weights: [1.0, 0.9, 0.7, 0.5, 0.3]")
        print("5. Can customize weights for different streaming scenarios")
        print()
        print("Usage in Prism:")
        print("  abr = QoEOptABR(priority_weights=[1.0, 0.9, 0.7, 0.5, 0.3])")
        print()
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == '__main__':
    sys.exit(main())
