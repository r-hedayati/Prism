#!/usr/bin/env python3
"""
Run Prism experiment with QoEOptABR
"""

import sys
from pathlib import Path
# Resolve <repo>/src regardless of the working directory this is run from.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))


def run_experiment(
    mpd_path: Path,
    content_dir: Path,
    network_trace: Path,
    fov_trace: Path,
    output_dir: Path = Path("results"),
    abr_config: dict = None
):
    """Run streaming experiment with QoEOptABR."""
    from abr.baselines import QoEOptABR
    
    # Default configuration
    if abr_config is None:
        abr_config = {
            "safety_factor": 0.9,
            "smoothing_factor": 2.0,
            "buffer_threshold": 2.0,
            "fov_weight": 1.0,
            "non_fov_weight": 0.1,
            "time_limit": 1.0,
            "verbose": False
        }
    
    print("="*70)
    print("QoEOptABR Streaming Experiment")
    print("="*70)
    print(f"MPD: {mpd_path}")
    print(f"Content: {content_dir}")
    print(f"Network: {network_trace}")
    print(f"FoV: {fov_trace}")
    print(f"Output: {output_dir}")
    print(f"\nABR Configuration:")
    for key, value in abr_config.items():
        print(f"  {key}: {value}")
    print("="*70)
    
    # Create ABR
    abr = QoEOptABR(**abr_config)
    
    print(f"\n✓ QoEOptABR initialized successfully")
    print(f"  Type: {type(abr).__name__}")
    print(f"  Requires predictor: {abr.abr_requires_predictor}")
    
    # Note: Full player integration would happen here
    # This script demonstrates the setup
    
    print("\n" + "="*70)
    print("Configuration validated!")
    print("="*70)
    print("\nTo run actual streaming simulation:")
    print("  1. Ensure Player, Video, Network, Fov classes are available")
    print("  2. Initialize system components")
    print("  3. Create player with QoEOptABR")
    print("  4. Call player.run()")
    print("\nSee INTEGRATION_GUIDE.md for complete examples.")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Run QoEOptABR experiment",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Use balanced preset
  python src/scripts/run_qoeopt_experiment.py --preset balanced \\
      --mpd data/video.mpd --content-dir data/content \\
      --network-trace data/network.csv --fov-trace data/fov.csv

  # Custom parameters
  python src/scripts/run_qoeopt_experiment.py \\
      --mpd data/video.mpd --content-dir data/content \\
      --network-trace data/network.csv --fov-trace data/fov.csv \\
      --safety-factor 0.92 --smoothing-factor 2.5 --verbose

  # Conservative for unstable networks
  python src/scripts/run_qoeopt_experiment.py --preset conservative \\
      --mpd data/video.mpd --content-dir data/content \\
      --network-trace data/network.csv --fov-trace data/fov.csv
        """
    )
    
    parser.add_argument("--mpd", type=Path, required=True, 
                       help="Path to MPD manifest file")
    parser.add_argument("--content-dir", type=Path, required=True,
                       help="Directory with video content")
    parser.add_argument("--network-trace", type=Path, required=True,
                       help="Network trace CSV file")
    parser.add_argument("--fov-trace", type=Path, required=True,
                       help="FoV trace CSV file")
    parser.add_argument("--output-dir", type=Path, default=Path("results/qoeopt"),
                       help="Output directory for results (default: results/qoeopt)")
    
    # QoEOptABR parameters
    abr_group = parser.add_argument_group('QoEOptABR parameters')
    abr_group.add_argument("--safety-factor", type=float, default=0.9,
                          help="Bandwidth safety factor (default: 0.9)")
    abr_group.add_argument("--smoothing-factor", type=float, default=2.0,
                          help="Maximum quality change for FoV tiles (default: 2.0)")
    abr_group.add_argument("--buffer-threshold", type=float, default=2.0,
                          help="Minimum buffer threshold in seconds (default: 2.0)")
    abr_group.add_argument("--fov-weight", type=float, default=1.0,
                          help="Weight for tiles in FoV (default: 1.0)")
    abr_group.add_argument("--non-fov-weight", type=float, default=0.1,
                          help="Weight for tiles outside FoV (default: 0.1)")
    abr_group.add_argument("--time-limit", type=float, default=1.0,
                          help="Gurobi solver time limit in seconds (default: 1.0)")
    abr_group.add_argument("--verbose", action="store_true",
                          help="Enable verbose Gurobi output")
    
    # Preset configurations
    parser.add_argument("--preset", choices=[
        "balanced", "conservative", "aggressive", "low-latency", "bandwidth-limited"
    ], help="Use a preset configuration (overrides individual parameters)")
    
    args = parser.parse_args()
    
    # Preset configurations
    presets = {
        "balanced": {
            "safety_factor": 0.9,
            "smoothing_factor": 2.0,
            "buffer_threshold": 2.0,
            "fov_weight": 1.0,
            "non_fov_weight": 0.1,
            "time_limit": 1.0,
            "verbose": False
        },
        "conservative": {
            "safety_factor": 0.95,
            "smoothing_factor": 1.0,
            "buffer_threshold": 5.0,
            "fov_weight": 1.0,
            "non_fov_weight": 0.1,
            "time_limit": 1.0,
            "verbose": False
        },
        "aggressive": {
            "safety_factor": 0.85,
            "smoothing_factor": 3.0,
            "buffer_threshold": 1.5,
            "fov_weight": 2.0,
            "non_fov_weight": 0.05,
            "time_limit": 0.5,
            "verbose": False
        },
        "low-latency": {
            "safety_factor": 0.88,
            "smoothing_factor": 2.5,
            "buffer_threshold": 1.0,
            "fov_weight": 1.5,
            "non_fov_weight": 0.1,
            "time_limit": 0.3,
            "verbose": False
        },
        "bandwidth-limited": {
            "safety_factor": 0.98,
            "smoothing_factor": 1.5,
            "buffer_threshold": 4.0,
            "fov_weight": 3.0,
            "non_fov_weight": 0.02,
            "time_limit": 1.5,
            "verbose": False
        }
    }
    
    # Use preset or custom configuration
    if args.preset:
        abr_config = presets[args.preset]
        print(f"\n🎯 Using preset: {args.preset}")
    else:
        abr_config = {
            "safety_factor": args.safety_factor,
            "smoothing_factor": args.smoothing_factor,
            "buffer_threshold": args.buffer_threshold,
            "fov_weight": args.fov_weight,
            "non_fov_weight": args.non_fov_weight,
            "time_limit": args.time_limit,
            "verbose": args.verbose
        }
        print(f"\n🎯 Using custom configuration")
    
    # Validate paths
    if not args.mpd.exists():
        print(f"❌ Error: MPD file not found: {args.mpd}")
        sys.exit(1)
    if not args.content_dir.exists():
        print(f"❌ Error: Content directory not found: {args.content_dir}")
        sys.exit(1)
    if not args.network_trace.exists():
        print(f"❌ Error: Network trace not found: {args.network_trace}")
        sys.exit(1)
    if not args.fov_trace.exists():
        print(f"❌ Error: FoV trace not found: {args.fov_trace}")
        sys.exit(1)
    
    # Run experiment
    try:
        run_experiment(
            mpd_path=args.mpd,
            content_dir=args.content_dir,
            network_trace=args.network_trace,
            fov_trace=args.fov_trace,
            output_dir=args.output_dir,
            abr_config=abr_config
        )
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
