#!/usr/bin/env python3
"""
Example: Using QoEOptABR in a Streaming Scenario

This example demonstrates how to use the QoEOptABR algorithm
in different streaming configurations.
"""

import sys
from pathlib import Path
# Resolve <repo>/src regardless of the working directory this is run from.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from abr.baselines import QoEOptABR


def example_conservative_streaming():
    """
    Example 1: Conservative streaming for unstable networks
    - Higher safety factor
    - More buffer safety
    - Smoother quality transitions
    """
    print("="*70)
    print("Example 1: Conservative Streaming (Unstable Network)")
    print("="*70)
    
    abr = QoEOptABR(
        safety_factor=0.95,        # Very conservative bandwidth estimation
        smoothing_factor=1.0,      # Minimal quality changes
        buffer_threshold=5.0,      # Large buffer safety margin
        fov_weight=1.0,
        non_fov_weight=0.1,
        time_limit=1.0,
        verbose=False
    )
    
    print(f"""
Configuration:
  Purpose: Maximize stability for unstable networks
  
  Safety Factor: {abr.safety_factor} (very conservative)
    → Uses 95% of estimated bandwidth
    → Guards against bandwidth overestimation
    
  Smoothing Factor: {abr.smoothing_factor} (minimal changes)
    → Quality changes ≤ 1 level at a time
    → Prevents jarring quality switches
    
  Buffer Threshold: {abr.buffer_threshold}s (large safety margin)
    → Maintains 5 seconds of buffered content
    → Strong protection against rebuffering
    
  Use Case: Mobile networks, cellular streaming, unstable WiFi
""")


def example_aggressive_quality():
    """
    Example 2: Aggressive quality optimization for stable networks
    - Lower safety factor
    - Allows larger quality jumps
    - Minimal buffer threshold
    """
    print("="*70)
    print("Example 2: Aggressive Quality (Stable Network)")
    print("="*70)
    
    abr = QoEOptABR(
        safety_factor=0.85,        # Aggressive bandwidth usage
        smoothing_factor=3.0,      # Allow larger quality changes
        buffer_threshold=1.5,      # Minimal buffer safety
        fov_weight=2.0,           # Heavily prioritize FoV
        non_fov_weight=0.05,      # Minimize non-FoV bandwidth
        time_limit=0.5,           # Fast decisions
        verbose=False
    )
    
    print(f"""
Configuration:
  Purpose: Maximize quality for stable, high-bandwidth networks
  
  Safety Factor: {abr.safety_factor} (aggressive)
    → Uses 85% of estimated bandwidth
    → Maximizes bitrate utilization
    
  Smoothing Factor: {abr.smoothing_factor} (flexible)
    → Quality changes ≤ 3 levels at a time
    → Quick adaptation to bandwidth changes
    
  Buffer Threshold: {abr.buffer_threshold}s (minimal)
    → Reduces buffering overhead
    → Assumes stable network
    
  FoV Weight: {abr.fov_weight} (high priority)
  Non-FoV Weight: {abr.non_fov_weight} (minimal bandwidth)
    → Maximizes quality where user is looking
    → Aggressive bandwidth savings on periphery
    
  Use Case: Wired connections, enterprise networks, data centers
""")


def example_balanced_streaming():
    """
    Example 3: Balanced streaming (default configuration)
    - Good balance between quality and stability
    """
    print("="*70)
    print("Example 3: Balanced Streaming (Recommended Default)")
    print("="*70)
    
    abr = QoEOptABR()  # Use defaults
    
    print(f"""
Configuration:
  Purpose: General-purpose streaming for typical scenarios
  
  Safety Factor: {abr.safety_factor} (balanced)
    → Uses 90% of estimated bandwidth
    → Good balance between utilization and safety
    
  Smoothing Factor: {abr.smoothing_factor} (moderate)
    → Quality changes ≤ 2 levels at a time
    → Smooth but responsive adaptation
    
  Buffer Threshold: {abr.buffer_threshold}s (adequate)
    → Maintains 2 seconds of buffer
    → Standard safety margin
    
  FoV Weight: {abr.fov_weight}
  Non-FoV Weight: {abr.non_fov_weight}
    → 10x quality preference for FoV tiles
    → Moderate bandwidth savings on periphery
    
  Use Case: Home WiFi, typical broadband, mixed conditions
""")


def example_low_latency():
    """
    Example 4: Low-latency streaming for real-time applications
    - Fast solver decisions
    - Minimal buffer requirements
    """
    print("="*70)
    print("Example 4: Low-Latency Streaming")
    print("="*70)
    
    abr = QoEOptABR(
        safety_factor=0.88,
        smoothing_factor=2.5,
        buffer_threshold=1.0,      # Minimal buffering
        fov_weight=1.5,
        non_fov_weight=0.1,
        time_limit=0.3,           # Very fast decisions (300ms)
        verbose=False
    )
    
    print(f"""
Configuration:
  Purpose: Real-time/interactive streaming with minimal delay
  
  Time Limit: {abr.time_limit}s (very fast)
    → Optimization completes in 300ms
    → Ensures real-time decision making
    
  Buffer Threshold: {abr.buffer_threshold}s (minimal latency)
    → Reduces end-to-end latency
    → Suitable for interactive applications
    
  Use Case: Video conferencing, cloud gaming, live events
""")


def example_bandwidth_constrained():
    """
    Example 5: Bandwidth-constrained streaming
    - Very conservative bandwidth usage
    - Heavy FoV prioritization
    """
    print("="*70)
    print("Example 5: Bandwidth-Constrained Streaming")
    print("="*70)
    
    abr = QoEOptABR(
        safety_factor=0.98,        # Extremely conservative
        smoothing_factor=1.5,
        buffer_threshold=4.0,      # Large safety margin
        fov_weight=3.0,           # Extreme FoV prioritization
        non_fov_weight=0.02,      # Minimal non-FoV bandwidth
        time_limit=1.5,
        verbose=False
    )
    
    print(f"""
Configuration:
  Purpose: Maximize quality under severe bandwidth constraints
  
  Safety Factor: {abr.safety_factor} (extremely conservative)
    → Uses 98% bandwidth estimate (very safe)
    → Guards against any bandwidth fluctuation
    
  FoV Weight: {abr.fov_weight}
  Non-FoV Weight: {abr.non_fov_weight}
    → 150x quality preference for FoV
    → Extreme bandwidth savings on periphery
    → Focuses all bandwidth on visible content
    
  Buffer Threshold: {abr.buffer_threshold}s (large safety)
    → Prevents rebuffering in constrained scenarios
    
  Use Case: Low-bandwidth networks, congested networks, metered connections
""")


def comparison_table():
    """Print comparison table of different configurations."""
    print("\n" + "="*70)
    print("Configuration Comparison")
    print("="*70)
    print("""
┌─────────────────────┬──────────┬───────────┬──────────┬──────────────┐
│ Configuration       │ Safety   │ Smoothing │ Buffer   │ Best For     │
│                     │ Factor   │ Factor    │ Thresh.  │              │
├─────────────────────┼──────────┼───────────┼──────────┼──────────────┤
│ Conservative        │ 0.95     │ 1.0       │ 5.0s     │ Unstable net │
│ Aggressive Quality  │ 0.85     │ 3.0       │ 1.5s     │ Stable net   │
│ Balanced (Default)  │ 0.90     │ 2.0       │ 2.0s     │ General use  │
│ Low Latency         │ 0.88     │ 2.5       │ 1.0s     │ Real-time    │
│ Bandwidth Limited   │ 0.98     │ 1.5       │ 4.0s     │ Low BW       │
└─────────────────────┴──────────┴───────────┴──────────┴──────────────┘

Quality Prioritization:
  • Conservative:      FoV=1.0,  Non-FoV=0.1  (10x difference)
  • Aggressive:        FoV=2.0,  Non-FoV=0.05 (40x difference)
  • Balanced:          FoV=1.0,  Non-FoV=0.1  (10x difference)
  • Low Latency:       FoV=1.5,  Non-FoV=0.1  (15x difference)
  • Bandwidth Limited: FoV=3.0,  Non-FoV=0.02 (150x difference)
""")


def main():
    """Run all examples."""
    print("\n")
    print("╔" + "="*68 + "╗")
    print("║" + " "*15 + "QoEOptABR Configuration Examples" + " "*21 + "║")
    print("╚" + "="*68 + "╝")
    print("\n")
    
    example_conservative_streaming()
    print("\n")
    
    example_aggressive_quality()
    print("\n")
    
    example_balanced_streaming()
    print("\n")
    
    example_low_latency()
    print("\n")
    
    example_bandwidth_constrained()
    print("\n")
    
    comparison_table()
    
    print("\n" + "="*70)
    print("Configuration Guidelines")
    print("="*70)
    print("""
Choosing the Right Configuration:

1. NETWORK STABILITY
   • Stable/wired → Lower safety factor (0.85-0.88)
   • Variable/WiFi → Medium safety factor (0.90-0.92)
   • Unstable/mobile → High safety factor (0.95-0.98)

2. QUALITY REQUIREMENTS
   • Premium quality → High FoV weight (2.0-3.0)
   • Standard quality → Medium FoV weight (1.0-1.5)
   • Bandwidth saving → Very high FoV weight (3.0+), low non-FoV

3. LATENCY REQUIREMENTS
   • Interactive/real-time → Low buffer threshold (1.0-1.5s)
   • Standard streaming → Medium buffer threshold (2.0-3.0s)
   • Highly stable → High buffer threshold (4.0-5.0s)

4. USER EXPERIENCE
   • Smooth experience → Low smoothing factor (1.0-1.5)
   • Adaptive experience → Medium smoothing factor (2.0-2.5)
   • Quick adaptation → High smoothing factor (3.0+)

5. SOLVER PERFORMANCE
   • Few tiles/qualities → Longer time limit (1.5-2.0s)
   • Many tiles/qualities → Shorter time limit (0.3-0.5s)
   • Real-time critical → Very short time limit (0.2-0.3s)
""")
    
    print("\n" + "="*70)
    print("Getting Started")
    print("="*70)
    print("""
Quick Start:
  1. Start with default configuration (balanced)
  2. Monitor performance metrics (quality, rebuffering, switches)
  3. Adjust parameters based on observed behavior
  4. Test under various network conditions
  5. Fine-tune for your specific use case

Integration:
  from abr.baselines import QoEOptABR
  
  abr = QoEOptABR(safety_factor=0.9, ...)
  decision = abr.decide(tiles, ..., network, fov, buffer, clock)

For detailed documentation, see: QoEOptABR_README.md
""")


if __name__ == "__main__":
    main()
