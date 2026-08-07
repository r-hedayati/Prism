#!/usr/bin/env python3
"""
Standalone test for QoEOptABR with synthetic data.

This script creates synthetic tile data and tests the optimization model
without requiring the full Prism infrastructure.
"""

import sys
from dataclasses import dataclass
from typing import Dict, List
import random
import json
from pathlib import Path

# Add src to path
# Resolve <repo>/src regardless of the working directory this is run from.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

try:
    import gurobipy as gp
    from gurobipy import GRB
    GUROBI_AVAILABLE = True
except ImportError:
    GUROBI_AVAILABLE = False
    print("WARNING: Gurobi not available. Install with: pip install gurobipy")


@dataclass
class TileRepresentation:
    """Synthetic representation of a tile quality level."""
    rep_idx: int
    size_bits: int
    duration_s: float
    
    @property
    def bitrate(self):
        return self.size_bits / self.duration_s if self.duration_s > 0 else 0


@dataclass
class SyntheticTile:
    """Synthetic tile with multiple quality levels."""
    unique_id: str
    component_options: Dict[str, List[TileRepresentation]]


class MockNetwork:
    """Mock network for testing."""
    def __init__(self, bandwidth_bps: float):
        self.bandwidth_bps = bandwidth_bps
    
    def get_instantaneous_bandwidth(self, time):
        return self.bandwidth_bps


class MockBuffer:
    """Mock buffer for testing."""
    def __init__(self, level_seconds: float):
        self.level_seconds = level_seconds
    
    def get_buffer_level(self):
        return self.level_seconds


class MockClock:
    """Mock clock for testing."""
    def __init__(self):
        self.time = 0.0
    
    def get_time(self):
        return self.time


class MockFov:
    """Mock FoV for testing."""
    def __init__(self, visible_tiles: List[str]):
        self.visible_tiles = set(visible_tiles)


def generate_synthetic_tiles(
    num_tiles: int = 8,
    num_quality_levels: int = 5,
    segment_duration: float = 1.0,
    base_bitrate: float = 500_000  # 500 kbps base
) -> List[SyntheticTile]:
    """
    Generate synthetic V3C tiles with 4 components (atlas, attribute, occupancy, geometry).
    
    Each tile has 4 separate V3C bitstreams:
    - Atlas: Video coding of patch info (typically smallest)
    - Occupancy: Binary occupancy map (small)
    - Geometry: 3D geometry positions (medium-large)
    - Attribute: Color/texture information (largest)
    
    The optimizer can independently select quality levels for each component.
    
    Args:
        num_tiles: Number of tiles (e.g., 4, 8, 16)
        num_quality_levels: Number of quality levels (e.g., 3, 5, 7)
        segment_duration: Duration of each segment in seconds
        base_bitrate: Base bitrate for lowest quality in bps
    
    Returns:
        List of synthetic V3C tiles
    """
    tiles = []
    
    # Bitrate proportions for V3C components (typical distribution)
    # Based on V3C/VPCC characteristics
    # Keys must match the component names the MPD parser emits
    # (mpd_parser.CORE_COMPONENTS = {"geom", "occp", "attr"} plus "atlas"),
    # otherwise QoEOptABR's per-component constraints raise KeyError.
    component_proportions = {
        "atlas": 0.05,   # ~5%  - patch info, typically video coded
        "occp": 0.10,    # ~10% - binary occupancy map
        "geom": 0.40,    # ~40% - 3D positions
        "attr": 0.45     # ~45% - colour/texture data
    }
    
    for tile_idx in range(num_tiles):
        tile_id = f"tile_{tile_idx}"
        
        component_options = {}
        
        # Create representations for each V3C component
        for component, proportion in component_proportions.items():
            reps = []
            component_base_bitrate = base_bitrate * proportion
            
            for quality_idx in range(num_quality_levels):
                # Exponential bitrate increase: 1x, 1.5x, 2.25x, 3.4x, 5.1x
                bitrate_multiplier = 1.5 ** quality_idx
                bitrate = component_base_bitrate * bitrate_multiplier
                size_bits = int(bitrate * segment_duration)
                
                rep = TileRepresentation(
                    rep_idx=quality_idx,
                    size_bits=size_bits,
                    duration_s=segment_duration
                )
                reps.append(rep)
            
            component_options[component] = reps
        
        # Create V3C tile with all 4 components
        tile = SyntheticTile(
            unique_id=tile_id,
            component_options=component_options
        )
        tiles.append(tile)
    
    return tiles


def print_tile_info(tiles: List[SyntheticTile]):
    """Print information about synthetic V3C tiles."""
    print("\n" + "="*80)
    print("SYNTHETIC V3C TILE DATASET")
    print("="*80)
    
    print(f"\nNumber of tiles: {len(tiles)}")
    
    if tiles:
        first_tile = tiles[0]
        components = list(first_tile.component_options.keys())
        first_component = components[0]
        reps = first_tile.component_options[first_component]
        print(f"Components per tile: {len(components)} (V3C: {', '.join(components)})")
        print(f"Quality levels per component: {len(reps)}")
        print(f"Segment duration: {reps[0].duration_s}s")
        
        print(f"\nQuality ladder per component (bitrates):")
        for component in components:
            print(f"\n  {component.upper()}:")
            reps = first_tile.component_options[component]
            for rep in reps:
                print(f"    Level {rep.rep_idx}: {rep.bitrate/1_000:.1f} kbps ({rep.size_bits/8_000:.1f} KB)")
        
        # Calculate total bitrates for different quality selections
        print(f"\nTotal bitrate examples (all tiles):")
        
        # All components at lowest quality
        total_low = sum(
            sum(tile.component_options[comp][0].bitrate for comp in components)
            for tile in tiles
        )
        print(f"  All components at level 0: {total_low/1_000_000:.2f} Mbps")
        
        # All components at highest quality
        total_high = sum(
            sum(tile.component_options[comp][-1].bitrate for comp in components)
            for tile in tiles
        )
        print(f"  All components at level {len(reps)-1}: {total_high/1_000_000:.2f} Mbps")
        
        # Mixed quality example (geometry and attribute high, others low)
        total_mixed = sum(
            tile.component_options["atlas"][0].bitrate +
            tile.component_options["occp"][0].bitrate +
            tile.component_options["geom"][-1].bitrate +
            tile.component_options["attr"][-1].bitrate
            for tile in tiles
        )
        print(f"  Mixed (atlas/occ=0, geom/attr={len(reps)-1}): {total_mixed/1_000_000:.2f} Mbps")


def create_test_scenario(scenario_name: str) -> Dict:
    """Create a test scenario with specific characteristics."""
    scenarios = {
        "basic": {
            "name": "Basic Test (4 tiles, 4 qualities)",
            "num_tiles": 4,
            "num_qualities": 4,
            "bandwidth_mbps": 10.0,
            "buffer_level": 5.0,
            "visible_tiles": [0, 1],  # Half visible
            "description": "Simple scenario with 4 tiles, 2 in FoV"
        },
        "medium": {
            "name": "Medium Complexity (8 tiles, 5 qualities)",
            "num_tiles": 8,
            "num_qualities": 5,
            "bandwidth_mbps": 15.0,
            "buffer_level": 3.0,
            "visible_tiles": [0, 1, 2, 3],  # Half visible
            "description": "Medium scenario with 8 tiles, 4 in FoV"
        },
        "constrained": {
            "name": "Bandwidth Constrained (8 tiles, 5 qualities, low BW)",
            "num_tiles": 8,
            "num_qualities": 5,
            "bandwidth_mbps": 5.0,  # Very low bandwidth
            "buffer_level": 2.0,
            "visible_tiles": [0, 1],  # Only 2 visible
            "description": "Low bandwidth forces quality tradeoffs"
        },
        "high_quality": {
            "name": "High Quality Streaming (16 tiles, 5 qualities)",
            "num_tiles": 16,
            "num_qualities": 5,
            "bandwidth_mbps": 50.0,  # High bandwidth
            "buffer_level": 10.0,
            "visible_tiles": list(range(8)),  # Half visible
            "description": "High bandwidth allows high quality for FoV"
        },
        "all_visible": {
            "name": "All Tiles Visible (8 tiles, 5 qualities)",
            "num_tiles": 8,
            "num_qualities": 5,
            "bandwidth_mbps": 20.0,
            "buffer_level": 5.0,
            "visible_tiles": list(range(8)),  # All visible
            "description": "All tiles in FoV, bandwidth must be distributed"
        },
        "stress_test": {
            "name": "Stress Test (32 tiles, 7 qualities)",
            "num_tiles": 32,
            "num_qualities": 7,
            "bandwidth_mbps": 30.0,
            "buffer_level": 4.0,
            "visible_tiles": list(range(12)),
            "description": "Large problem to test solver performance"
        }
    }
    
    return scenarios.get(scenario_name, scenarios["basic"])


def run_qoeopt_test(
    tiles: List[SyntheticTile],
    bandwidth_bps: float,
    buffer_level: float,
    visible_tile_ids: List[str],
    abr_config: Dict = None
):
    """Run QoEOptABR with synthetic data."""
    
    if not GUROBI_AVAILABLE:
        print("\n❌ Cannot run test: Gurobi not installed")
        return None
    
    from abr.baselines import QoEOptABR
    
    # Default config
    if abr_config is None:
        abr_config = {
            "safety_factor": 0.9,
            "smoothing_factor": 2.0,
            "buffer_threshold": 2.0,
            "priority_weights": [1.0, 0.9, 0.7, 0.5, 0.3],
            "time_limit": 2.0,
            "verbose": False
        }
    
    # Create ABR
    abr = QoEOptABR(**abr_config)
    
    # Create mock objects
    network = MockNetwork(bandwidth_bps)
    buffer = MockBuffer(buffer_level)
    clock = MockClock()
    fov = MockFov(visible_tile_ids)
    
    # Create proportions (FoV predictions)
    proportions = {
        tile.unique_id: 1.0 if tile.unique_id in visible_tile_ids else 0.0
        for tile in tiles
    }
    
    print("\n" + "="*80)
    print("RUNNING QoEOptABR OPTIMIZATION")
    print("="*80)
    
    print(f"\nNetwork Conditions:")
    print(f"  Bandwidth: {bandwidth_bps/1_000_000:.2f} Mbps")
    print(f"  Effective BW (safety={abr_config['safety_factor']}): {bandwidth_bps*abr_config['safety_factor']/1_000_000:.2f} Mbps")
    print(f"  Buffer level: {buffer_level:.1f}s")
    
    print(f"\nField of View:")
    print(f"  Visible tiles: {len(visible_tile_ids)}/{len(tiles)}")
    print(f"  Tile IDs: {', '.join(visible_tile_ids)}")
    
    print(f"\nABR Configuration:")
    for key, value in abr_config.items():
        print(f"  {key}: {value}")
    
    # Extract tile info (similar to QoEOptABR internal method)
    tile_groups = {tile.unique_id: tile for tile in tiles}
    tile_info = {}
    
    # Get priority weights from config
    priority_weights = abr_config.get('priority_weights', [1.0, 0.9, 0.7, 0.5, 0.3])
    
    for tile_id, tile in tile_groups.items():
        # Assign priority based on FoV fraction
        fov_frac = proportions.get(tile_id, 0)
        if fov_frac > 0.8:
            priority = 0
        elif fov_frac > 0.5:
            priority = 1
        elif fov_frac > 0.2:
            priority = 2
        elif fov_frac > 0:
            priority = 3
        else:
            priority = 4
        
        tile_data = {
            'tile_id': tile_id,
            'components': {},
            'priority': priority,
            'weight': priority_weights[priority],
            'in_fov': fov_frac > 0,
            'fov_fraction': fov_frac
        }
        
        for comp, reps in tile.component_options.items():
            sorted_reps = sorted(reps, key=lambda r: r.size_bits)
            
            comp_data = {
                'reps': [],
                'segment_duration': sorted_reps[0].duration_s if sorted_reps else 1.0
            }
            
            for rep in sorted_reps:
                rep_data = {
                    'rep_idx': rep.rep_idx,
                    'size_bits': rep.size_bits,
                    'bitrate': rep.size_bits / max(rep.duration_s, 1e-9),
                    'quality': rep.rep_idx,
                    'duration': rep.duration_s
                }
                comp_data['reps'].append(rep_data)
            
            tile_data['components'][comp] = comp_data
        
        tile_info[tile_id] = tile_data
    
    # Run optimization
    print(f"\n{'='*80}")
    print("SOLVING OPTIMIZATION PROBLEM...")
    print(f"{'='*80}")
    
    import time
    start_time = time.time()
    
    try:
        decision = abr._solve_optimization(
            tile_info,
            bandwidth_bps * abr_config['safety_factor'],
            buffer_level,
            proportions
        )
        solve_time = time.time() - start_time
        
        print(f"\n✓ Optimization completed in {solve_time*1000:.2f} ms")
        
        # Analyze results
        analyze_results(decision, tiles, tile_info, proportions, bandwidth_bps)
        
        return decision
        
    except Exception as e:
        print(f"\n❌ Optimization failed: {e}")
        import traceback
        traceback.print_exc()
        return None


def analyze_results(decision, tiles, tile_info, proportions, bandwidth_bps):
    """Analyze and print V3C optimization results with per-component breakdown."""
    
    print("\n" + "="*80)
    print("OPTIMIZATION RESULTS")
    print("="*80)
    
    # Calculate metrics
    total_bitrate = 0
    total_quality = 0
    fov_quality = 0
    non_fov_quality = 0
    fov_tiles = 0
    non_fov_tiles = 0
    
    quality_distribution = {}
    component_quality_stats = {
        "atlas": {"total": 0, "count": 0, "fov": 0, "non_fov": 0},
        "occp": {"total": 0, "count": 0, "fov": 0, "non_fov": 0},
        "geom": {"total": 0, "count": 0, "fov": 0, "non_fov": 0},
        "attr": {"total": 0, "count": 0, "fov": 0, "non_fov": 0}
    }
    
    print("\nPer-Tile Decisions (V3C Components):")
    print(f"{'Tile':<12} {'FoV':<5} {'Atlas':<7} {'Occup':<7} {'Geom':<7} {'Attr':<7} {'Total BR':<12} {'Total Size':<12}")
    print("-" * 80)
    
    for tile in tiles:
        tile_id = tile.unique_id
        tile_data = tile_info[tile_id]
        in_fov = proportions.get(tile_id, 0) > 0
        
        tile_bitrate = 0
        tile_size = 0
        tile_quality_sum = 0
        component_qualities = {}
        
        for comp in ["atlas", "occp", "geom", "attr"]:
            if comp in tile_data['components']:
                comp_data = tile_data['components'][comp]
                quality_idx = decision.get(tile_id, {}).get(comp, 0)
                component_qualities[comp] = quality_idx
                
                # Find the representation
                for rep in comp_data['reps']:
                    if rep['rep_idx'] == quality_idx:
                        tile_bitrate += rep['bitrate']
                        tile_size += rep['size_bits']
                        tile_quality_sum += rep['quality']
                        
                        # Update component stats
                        component_quality_stats[comp]["total"] += rep['quality']
                        component_quality_stats[comp]["count"] += 1
                        if in_fov:
                            component_quality_stats[comp]["fov"] += rep['quality']
                        else:
                            component_quality_stats[comp]["non_fov"] += rep['quality']
                        break
        
        total_bitrate += tile_bitrate
        total_quality += tile_quality_sum
        
        if in_fov:
            fov_quality += tile_quality_sum
            fov_tiles += 1
        else:
            non_fov_quality += tile_quality_sum
            non_fov_tiles += 1
        
        # Track quality distribution (average across components)
        avg_quality = tile_quality_sum / 4  # 4 components
        quality_key = f"{avg_quality:.1f}"
        quality_distribution[quality_key] = quality_distribution.get(quality_key, 0) + 1
        
        fov_marker = "✓" if in_fov else " "
        print(f"{tile_id:<12} {fov_marker:<5} "
              f"{component_qualities.get('atlas', 0):<7} "
              f"{component_qualities.get('occp', 0):<7} "
              f"{component_qualities.get('geom', 0):<7} "
              f"{component_qualities.get('attr', 0):<7} "
              f"{tile_bitrate/1_000_000:<12.2f} "
              f"{tile_size/8_000_000:<12.2f}")
    
    num_components = 4
    print("\n" + "-"*80)
    print("SUMMARY STATISTICS")
    print("-"*80)
    
    print(f"\nBitrate Usage:")
    print(f"  Total bitrate: {total_bitrate/1_000_000:.2f} Mbps")
    print(f"  Available bandwidth: {bandwidth_bps/1_000_000:.2f} Mbps")
    print(f"  Utilization: {(total_bitrate/bandwidth_bps)*100:.1f}%")
    
    print(f"\nQuality Metrics (summed across 4 components):")
    print(f"  Average quality (all tiles): {total_quality/(len(tiles)*num_components):.2f}")
    if fov_tiles > 0:
        print(f"  Average quality (FoV tiles): {fov_quality/(fov_tiles*num_components):.2f}")
    if non_fov_tiles > 0:
        print(f"  Average quality (non-FoV tiles): {non_fov_quality/(non_fov_tiles*num_components):.2f}")
    
    if fov_tiles > 0 and non_fov_tiles > 0:
        fov_avg_q = fov_quality / (fov_tiles * num_components)
        non_fov_avg_q = non_fov_quality / (non_fov_tiles * num_components)
        # non_fov_avg_q is 0 whenever every non-FoV tile sits at quality 0 --
        # which is exactly what the fallback returns when the MILP is
        # infeasible (e.g. the bandwidth-constrained scenarios). Reporting the
        # ratio as undefined beats crashing the whole run on a divide-by-zero.
        if non_fov_avg_q > 0:
            print(f"  FoV to non-FoV quality ratio: {fov_avg_q / non_fov_avg_q:.2f}x")
        else:
            print("  FoV to non-FoV quality ratio: n/a (non-FoV tiles all at quality 0)")
    
    # Component-specific analysis
    print(f"\nPer-Component Quality Analysis:")
    print(f"{'Component':<12} {'Avg Quality':<15} {'FoV Avg':<12} {'Non-FoV Avg':<12}")
    print("-" * 60)
    for comp in ["atlas", "occp", "geom", "attr"]:
        stats = component_quality_stats[comp]
        if stats["count"] > 0:
            avg = stats["total"] / stats["count"]
            
            fov_count = fov_tiles
            non_fov_count = non_fov_tiles
            
            fov_avg = stats["fov"] / fov_count if fov_count > 0 else 0
            non_fov_avg = stats["non_fov"] / non_fov_count if non_fov_count > 0 else 0
            
            print(f"{comp:<12} {avg:<15.2f} {fov_avg:<12.2f} {non_fov_avg:<12.2f}")
    
    print(f"\nTile Breakdown:")
    print(f"  FoV tiles: {fov_tiles}")
    print(f"  Non-FoV tiles: {non_fov_tiles}")
    print(f"  Total tiles: {len(tiles)}")
    print(f"\nTotal decision variables: {len(tiles) * num_components} tile-components")
    
    # Check for mixed quality strategies
    print(f"\nMixed Quality Strategy Analysis:")
    tiles_with_mixed = 0
    for tile in tiles:
        tile_id = tile.unique_id
        qualities = []
        for comp in ["atlas", "occp", "geom", "attr"]:
            qualities.append(decision.get(tile_id, {}).get(comp, 0))
        if len(set(qualities)) > 1:
            tiles_with_mixed += 1
    
    print(f"  Tiles with mixed component qualities: {tiles_with_mixed}/{len(tiles)} ({tiles_with_mixed*100/len(tiles):.1f}%)")
    print(f"  Tiles with uniform component qualities: {len(tiles)-tiles_with_mixed}/{len(tiles)} ({(len(tiles)-tiles_with_mixed)*100/len(tiles):.1f}%)")


def run_scenario_test(scenario_name: str, abr_config: Dict = None):
    """Run a complete test scenario."""
    scenario = create_test_scenario(scenario_name)
    
    print("\n" + "="*80)
    print(f"TEST SCENARIO: {scenario['name']}")
    print("="*80)
    print(f"\nDescription: {scenario['description']}")
    print(f"\nConfiguration:")
    print(f"  Tiles: {scenario['num_tiles']}")
    print(f"  Quality levels: {scenario['num_qualities']}")
    print(f"  Bandwidth: {scenario['bandwidth_mbps']} Mbps")
    print(f"  Buffer level: {scenario['buffer_level']}s")
    print(f"  Visible tiles: {len(scenario['visible_tiles'])}/{scenario['num_tiles']}")
    
    # Generate tiles
    tiles = generate_synthetic_tiles(
        num_tiles=scenario['num_tiles'],
        num_quality_levels=scenario['num_qualities'],
        segment_duration=1.0,
        base_bitrate=500_000
    )
    
    # Print tile info
    print_tile_info(tiles)
    
    # Convert visible tile indices to IDs
    visible_tile_ids = [f"tile_{idx}" for idx in scenario['visible_tiles']]
    
    # Run optimization
    decision = run_qoeopt_test(
        tiles=tiles,
        bandwidth_bps=scenario['bandwidth_mbps'] * 1_000_000,
        buffer_level=scenario['buffer_level'],
        visible_tile_ids=visible_tile_ids,
        abr_config=abr_config
    )
    
    return decision is not None


def load_config_file(config_path):
    """Load test configuration from JSON file.
    
    Args:
        config_path: Path to JSON configuration file
        
    Returns:
        Dictionary containing configuration
    """
    try:
        with open(config_path, 'r') as f:
            config = json.load(f)
        return config
    except FileNotFoundError:
        print(f"ERROR: Config file not found: {config_path}")
        return None
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON in config file: {e}")
        return None


def run_config_tests(config_path, test_names=None, group_name=None):
    """Run tests from configuration file.
    
    Args:
        config_path: Path to JSON configuration file
        test_names: List of specific test names to run (optional)
        group_name: Name of comparison group to run (optional)
        
    Returns:
        Dictionary of test results
    """
    config = load_config_file(config_path)
    if config is None:
        return {}
    
    print("\n" + "╔" + "="*78 + "╗")
    print("║" + " "*15 + "QoEOptABR Config-Based Test Suite" + " "*30 + "║")
    print("╚" + "="*78 + "╝")
    print(f"\nTest Suite: {config.get('test_suite_name', 'Unknown')}")
    print(f"Description: {config.get('description', 'No description')}")
    print()
    
    # Determine which tests to run
    tests_to_run = []
    
    if group_name:
        # Run tests from a specific comparison group
        groups = config.get('comparison_groups', [])
        group = next((g for g in groups if g['group_name'] == group_name), None)
        if group:
            test_names = group['test_names']
            print(f"Running comparison group: {group_name}")
            print(f"Description: {group.get('description', '')}")
            print(f"Tests: {', '.join(test_names)}")
            print()
        else:
            print(f"ERROR: Comparison group '{group_name}' not found")
            print(f"Available groups: {[g['group_name'] for g in groups]}")
            return {}
    
    # Get test scenarios
    all_tests = config.get('test_scenarios', [])
    
    if test_names:
        # Run specific tests by name
        for name in test_names:
            test = next((t for t in all_tests if t['name'] == name), None)
            if test:
                tests_to_run.append(test)
            else:
                print(f"WARNING: Test '{name}' not found in config")
    else:
        # Run all tests
        tests_to_run = all_tests
    
    if not tests_to_run:
        print("ERROR: No tests to run")
        return {}
    
    print(f"Running {len(tests_to_run)} test(s)...\n")
    
    # Run tests
    results = {}
    for idx, test in enumerate(tests_to_run, 1):
        test_name = test['name']
        description = test.get('description', 'No description')
        scenario = test['scenario']
        abr_config = test['abr_config']
        
        print(f"\n{'─'*80}")
        print(f"Test {idx}/{len(tests_to_run)}: {test_name}")
        print(f"Description: {description}")
        print(f"Scenario: {scenario}")
        print(f"Priority Weights: {abr_config['priority_weights']}")
        print(f"{'─'*80}\n")
        
        try:
            success = run_scenario_test(scenario, abr_config)
            results[test_name] = {
                'status': 'PASS' if success else 'FAIL',
                'description': description,
                'scenario': scenario,
                'config': abr_config
            }
        except Exception as e:
            print(f"\n❌ Test failed with error: {e}")
            import traceback
            traceback.print_exc()
            results[test_name] = {
                'status': 'ERROR',
                'error': str(e),
                'description': description,
                'scenario': scenario
            }
    
    # Print summary
    print("\n" + "╔" + "="*78 + "╗")
    print("║" + " "*30 + "Test Summary" + " "*36 + "║")
    print("╚" + "="*78 + "╝\n")
    
    print(f"{'Test Name':<30} {'Status':<10} {'Scenario':<15} {'Priority Weights'}")
    print("─"*80)
    
    pass_count = 0
    fail_count = 0
    error_count = 0
    
    for test_name, result in results.items():
        status = result['status']
        scenario = result.get('scenario', 'N/A')
        weights = result.get('config', {}).get('priority_weights', [])
        weights_str = str(weights) if weights else 'N/A'
        
        status_symbol = {
            'PASS': '✓ PASS',
            'FAIL': '✗ FAIL',
            'ERROR': '❌ ERROR'
        }.get(status, status)
        
        print(f"{test_name:<30} {status_symbol:<10} {scenario:<15} {weights_str}")
        
        if status == 'PASS':
            pass_count += 1
        elif status == 'FAIL':
            fail_count += 1
        else:
            error_count += 1
    
    print("─"*80)
    print(f"\nTotal: {len(results)} | Passed: {pass_count} | Failed: {fail_count} | Errors: {error_count}")
    
    if pass_count == len(results):
        print("\n🎉 All tests passed!")
    
    return results


def list_config_tests(config_path):
    """List available tests and groups in config file.
    
    Args:
        config_path: Path to JSON configuration file
    """
    config = load_config_file(config_path)
    if config is None:
        return
    
    print("\n" + "="*80)
    print(f"Configuration File: {config_path}")
    print(f"Test Suite: {config.get('test_suite_name', 'Unknown')}")
    print(f"Description: {config.get('description', 'No description')}")
    print("="*80)
    
    # List individual tests
    tests = config.get('test_scenarios', [])
    print(f"\nAvailable Tests ({len(tests)}):")
    print("-"*80)
    print(f"{'Name':<25} {'Scenario':<15} {'Priority Weights'}")
    print("-"*80)
    
    for test in tests:
        name = test['name']
        scenario = test.get('scenario', 'N/A')
        weights = test.get('abr_config', {}).get('priority_weights', [])
        weights_str = str(weights)
        print(f"{name:<25} {scenario:<15} {weights_str}")
    
    # List comparison groups
    groups = config.get('comparison_groups', [])
    if groups:
        print(f"\nComparison Groups ({len(groups)}):")
        print("-"*80)
        
        for group in groups:
            name = group['group_name']
            desc = group.get('description', '')
            test_names = group.get('test_names', [])
            
            print(f"\n{name}:")
            print(f"  Description: {desc}")
            print(f"  Tests ({len(test_names)}): {', '.join(test_names)}")
    
    print()


def main():
    """Main test function."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Standalone test for QoEOptABR with synthetic data",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Available scenarios:
  basic          - 4 tiles, 4 qualities (simple test)
  medium         - 8 tiles, 5 qualities (medium complexity)
  constrained    - 8 tiles, 5 qualities, low bandwidth (stress test)
  high_quality   - 16 tiles, 5 qualities, high bandwidth
  all_visible    - 8 tiles, 5 qualities, all in FoV
  stress_test    - 32 tiles, 7 qualities (performance test)

Config File Examples:
  python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json
  python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --list
  python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --test-names default_priority aggressive_priority
  python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --group "Priority Weight Comparison"

Command Line Examples:
  python tests/test_qoeopt_standalone.py --scenario basic
  python tests/test_qoeopt_standalone.py --scenario constrained --verbose
  python tests/test_qoeopt_standalone.py --scenario stress_test --time-limit 5.0
  python tests/test_qoeopt_standalone.py --all
        """
    )
    
    # Config file options
    parser.add_argument("--config", type=str,
                       help="Path to JSON configuration file")
    parser.add_argument("--list", action="store_true",
                       help="List available tests and groups in config file")
    parser.add_argument("--test-names", type=str, nargs='+',
                       help="Specific test names to run from config")
    parser.add_argument("--group", type=str,
                       help="Run a specific comparison group from config")
    
    # Standalone test options
    parser.add_argument("--scenario", default="basic",
                       choices=["basic", "medium", "constrained", "high_quality", 
                               "all_visible", "stress_test"],
                       help="Test scenario to run (default: basic)")
    parser.add_argument("--all", action="store_true",
                       help="Run all test scenarios")
    parser.add_argument("--verbose", action="store_true",
                       help="Enable verbose Gurobi output")
    parser.add_argument("--time-limit", type=float, default=2.0,
                       help="Gurobi time limit in seconds (default: 2.0)")
    parser.add_argument("--priority-weights", type=float, nargs=5, 
                       default=[1.0, 0.9, 0.7, 0.5, 0.3],
                       metavar=('P0', 'P1', 'P2', 'P3', 'P4'),
                       help="Weights for 5 priority levels (default: 1.0 0.9 0.7 0.5 0.3)")
    
    args = parser.parse_args()
    
    if not GUROBI_AVAILABLE:
        print("\n" + "="*80)
        print("ERROR: Gurobi not available")
        print("="*80)
        print("\nGurobi is required to run the QoEOptABR optimizer.")
        print("\nInstallation:")
        print("  pip install gurobipy")
        print("\nLicense:")
        print("  Visit https://www.gurobi.com/downloads/ to get a license")
        print("  Free academic licenses are available")
        sys.exit(1)
    
    # Check if using config file mode
    if args.config:
        if args.list:
            # List available tests in config
            list_config_tests(args.config)
            sys.exit(0)
        else:
            # Run tests from config
            results = run_config_tests(
                args.config, 
                test_names=args.test_names,
                group_name=args.group
            )
            
            # Exit with appropriate code
            if results:
                failed = sum(1 for r in results.values() if r['status'] != 'PASS')
                sys.exit(0 if failed == 0 else 1)
            else:
                sys.exit(1)
    
    # Standard command-line mode (no config file)
    # ABR configuration
    abr_config = {
        "safety_factor": 0.9,
        "smoothing_factor": 2.0,
        "buffer_threshold": 2.0,
        "priority_weights": args.priority_weights,
        "time_limit": args.time_limit,
        "verbose": args.verbose
    }
    
    print("\n" + "╔" + "="*78 + "╗")
    print("║" + " "*20 + "QoEOptABR Standalone Test Suite" + " "*27 + "║")
    print("╚" + "="*78 + "╝")
    
    if args.all:
        # Run all scenarios
        scenarios = ["basic", "medium", "constrained", "high_quality", "all_visible", "stress_test"]
        results = {}
        
        for scenario in scenarios:
            try:
                success = run_scenario_test(scenario, abr_config)
                results[scenario] = "✓ PASS" if success else "✗ FAIL"
            except Exception as e:
                print(f"\n❌ Scenario {scenario} failed with error: {e}")
                results[scenario] = "✗ ERROR"
        
        # Print summary
        print("\n" + "="*80)
        print("TEST SUMMARY")
        print("="*80)
        for scenario, result in results.items():
            print(f"  {scenario:<20} {result}")
        
        passed = sum(1 for r in results.values() if "PASS" in r)
        total = len(results)
        print(f"\nPassed: {passed}/{total}")
        
        sys.exit(0 if passed == total else 1)
    else:
        # Run single scenario
        success = run_scenario_test(args.scenario, abr_config)
        
        if success:
            print("\n" + "="*80)
            print("✓ TEST PASSED")
            print("="*80)
            sys.exit(0)
        else:
            print("\n" + "="*80)
            print("✗ TEST FAILED")
            print("="*80)
            sys.exit(1)


if __name__ == "__main__":
    main()
