import random
from typing import Dict

# gurobipy is proprietary and optional: only QoEOptABR needs it. Importing it at
# module scope would make every other ABR in this file unimportable on a machine
# without Gurobi, so it is resolved lazily and QoEOptABR raises a clear error if
# it is missing.
try:
    import gurobipy as gp
    from gurobipy import GRB
    _GUROBI_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the local environment
    gp = None
    GRB = None
    _GUROBI_AVAILABLE = False

from core.event_logger import EventLogger

from abr.base import ABR

class RandomABR(ABR):
    def decide(self, tiles, segment_frames_path, network, fov, buffer, clock):
        decision = {}
        tile_groups = self.group_tiles(tiles)
        for tile_id, tile in tile_groups.items():
            decision[tile_id] = {
                component: random.randrange(len(reps))
                for component, reps in tile.component_options.items()
            }
        return decision

class MinQualityABR(ABR):
    def decide(self, tiles, segment_frames_path, network, fov, buffer, clock):
        decisions = {}
        for tile_id, tile in self.group_tiles(tiles).items():
            decisions[tile_id] = {
                comp: self.lowest_rep_idx(tile, comp) for comp in tile.component_options
            }
        return decisions

class MaxQualityABR(ABR):
    def decide(self, tiles, segment_frames_path, network, fov, buffer, clock):
        decisions = {}
        for tile_id, tile in self.group_tiles(tiles).items():
            decisions[tile_id] = {
                comp: self.highest_rep_idx(tile, comp) for comp in tile.component_options
            }
        return decisions

class BandwidthAwareABR(ABR):
    def __init__(self, safety_factor=0.8):
        self.safety_factor = safety_factor

    def decide(self, tiles, segment_frames_path, network, fov, buffer, clock):
        tile_groups = self.group_tiles(tiles)
        bw_available = network.get_instantaneous_bandwidth(clock.get_time()) * self.safety_factor
        bw_per_tile = bw_available / len(tile_groups) if tile_groups else 0

        decision = {}
        for tile_id, tile in tile_groups.items():
            num_components = len(tile.component_options)
            bw_per_component = bw_per_tile / max(1, num_components)
            tile_decision = {}
            for comp, reps in tile.component_options.items():
                reps_sorted = sorted(reps, key=lambda t: t.rep_idx)
                chosen = reps_sorted[0]
                for rep in reps_sorted:
                    if rep.size_bits / max(rep.duration_s, 1e-9) <= bw_per_component:
                        chosen = rep
                tile_decision[comp] = chosen.rep_idx
            decision[tile_id] = tile_decision
        return decision

class FoVRoundRobinABR(ABR):
    abr_requires_predictor = True
    def __init__(self, safety_factor=0.8):
        self.safety_factor = safety_factor    

    def decide(self, tiles, segment_frames_path, network, fov, buffer, clock):
        tile_groups = self.group_tiles(tiles)
        proportions = self.predict_fov(fov, tile_groups, segment_frames_path)
        bw_bps = network.get_instantaneous_bandwidth(clock.get_time()) * self.safety_factor
        if tile_groups:
            first_tile = next(iter(tile_groups.values()))
            first_component = next(iter(first_tile.component_options.values()))
            segment_duration = first_component[0].duration_s
        else:
            segment_duration = 1.0
        budget_bits = bw_bps * segment_duration

        decision = {}
        baseline_cost_bits = 0
        for tile_id, tile in tile_groups.items():
            tile_decision = {}
            for comp, reps in tile.component_options.items():
                reps_sorted = sorted(reps, key=lambda t: t.size_bits)
                lowest = reps_sorted[0]
                tile_decision[comp] = lowest.rep_idx
                baseline_cost_bits += lowest.size_bits
            decision[tile_id] = tile_decision

        remaining_bits = max(budget_bits - baseline_cost_bits, 0)

        upgradable = []
        for tile_id, tile in tile_groups.items():
            if proportions.get(tile_id, 0) <= 0:
                continue
            for comp, reps in tile.component_options.items():
                sorted_reps = sorted(reps, key=lambda t: t.size_bits)
                upgradable.append(
                    {
                        "tile_id": tile_id,
                        "component": comp,
                        "reps_sorted": sorted_reps,
                        "current_idx": 0,
                    }
                )

        idx = 0
        while remaining_bits > 0 and upgradable:
            upgrade = upgradable[idx % len(upgradable)]
            if upgrade["current_idx"] + 1 < len(upgrade["reps_sorted"]):
                next_rep = upgrade["reps_sorted"][upgrade["current_idx"] + 1]
                if next_rep.size_bits <= remaining_bits:
                    decision[upgrade["tile_id"]][upgrade["component"]] = next_rep.rep_idx
                    upgrade["current_idx"] += 1
                    remaining_bits -= next_rep.size_bits
            idx += 1
            if idx > len(upgradable) * 5:
                break

        return decision

class FoVAwareUniformABR(ABR):
    """Uniform quality for all tiles in FoV, respecting available bandwidth."""
    abr_requires_predictor = True
    def __init__(self, safety_factor: float = 0.8):
        self.safety_factor = safety_factor

    def decide(self, tiles, segment_frames_path, network, fov, buffer, clock) -> Dict[str, Dict[str, int]]:
        decision = {}
        tile_groups = self.group_tiles(tiles)

        # Predict FoV fractions for one representative per tile
        proportions = self.predict_fov(fov, tile_groups, segment_frames_path)
        visible_tiles = [tile_id for tile_id in tile_groups if proportions.get(tile_id, 0.0) > 0]
        self.logger.info(f"FoV Aware Uniform ABR Visible Tiles: {visible_tiles}")
        bw = network.get_instantaneous_bandwidth(clock.get_time()) * self.safety_factor
        bw_per_tile = bw / len(visible_tiles) if visible_tiles else 0

        for tile_id, tile in tile_groups.items():
            tile_decision = {}
            for comp, reps in tile.component_options.items():
                reps_sorted = sorted(reps, key=lambda r: r.size_bits)
                max_level = 0
                if tile_id in visible_tiles:
                    for rep in reps_sorted:
                        if rep.size_bits / max(rep.duration_s, 1e-9) <= bw_per_tile:
                            max_level = max(max_level, rep.rep_idx)
                tile_decision[comp] = max_level if tile_id in visible_tiles else reps_sorted[0].rep_idx
            decision[tile_id] = tile_decision
        self.logger.info(f"FoV ABR Result: {decision}, Proportions: {proportions}, BW: {bw:.2f} bps")
        return decision

class QoEOptABR(ABR):
    """
    QoE-Optimized ABR using Gurobi solver for tile-based DASH streaming.
    
    Supports 5 priority levels for tiles with configurable weights.
    
    Optimization model:
    maximize: sum_{i,j} w_i * q_j * x_ij
    
    Constraints:
    1. x_ij binary: quality selector
    2. sum_j x_ij = 1: each tile gets exactly one quality
    3. sum_j q_j * x_ij <= Q^t_i: respect quality threshold per tile (priority-based)
    4. |Q'_i - sum_j q_j * x_ij| <= SF: smooth quality transitions for FoV tiles
    5. sum_{i,j} b_ij * x_ij <= BW: total bitrate under bandwidth
    6. BL - sum_{i,j} S^t_ij * x_ij / BW >= BT - T_s: buffer safety
    """
    abr_requires_predictor = True
    
    def __init__(self, 
                 safety_factor: float = 0.9,
                 smoothing_factor: float = 2.0,
                 buffer_threshold: float = 2.0,
                 priority_weights: list = None,
                 time_limit: float = 1.0,
                 verbose: bool = False):
        """
        Args:
            safety_factor: Bandwidth safety factor (default: 0.9)
            smoothing_factor: Maximum quality change for FoV tiles (SF) (default: 2.0)
            buffer_threshold: Minimum buffer threshold in seconds (BT) (default: 2.0)
            priority_weights: List of 5 weights for priority levels from highest to lowest
                            (default: [1.0, 0.9, 0.7, 0.5, 0.3])
            time_limit: Gurobi time limit in seconds (default: 1.0)
            verbose: Enable Gurobi verbose output (default: False)
        """
        if not _GUROBI_AVAILABLE:
            raise ImportError(
                "QoEOptABR requires the optional 'gurobipy' package and a Gurobi "
                "licence. Install it with 'pip install gurobipy' (free academic "
                "licences: https://www.gurobi.com/academia/), or choose another "
                "ABR -- the rest of this module works without it."
            )

        # ABR.__init__ creates self.logger; QoEOptABR logs during decide(), so
        # without this it only works when Player happens to assign abr.logger.
        super().__init__()

        self.safety_factor = safety_factor
        self.smoothing_factor = smoothing_factor
        self.buffer_threshold = buffer_threshold
        
        # Priority weights for 5 priority levels (highest to lowest)
        if priority_weights is None:
            self.priority_weights = [1.0, 0.9, 0.7, 0.5, 0.3]
        else:
            if len(priority_weights) != 5:
                raise ValueError("priority_weights must contain exactly 5 values")
            self.priority_weights = priority_weights
        
        self.time_limit = time_limit
        self.verbose = verbose
        
        # Track previous quality decisions for smoothing constraint
        self.previous_quality = {}
        
    def decide(self, tiles, segment_frames_path, network, fov, buffer, clock):
        """Solve the QoE-Opt optimization problem using Gurobi."""
        tile_groups = self.group_tiles(tiles)
        
        if not tile_groups:
            return {}
        
        # Get FoV predictions
        proportions = self.predict_fov(fov, tile_groups, segment_frames_path)
        
        # Get current system state
        bw = network.get_instantaneous_bandwidth(clock.get_time()) * self.safety_factor
        buffer_level = buffer.buffer_duration_s()
        
        # Extract tile and quality information
        tile_info = self._extract_tile_info(tile_groups, proportions)
        # self.logger.info(f"Tile Info: {tile_info}, Proportions: {proportions}, BW: {bw:.2f} bps, Buffer: {buffer_level:.2f} s")
        
        try:
            # Solve optimization
            decision = self._solve_optimization(
                tile_info, 
                bw, 
                buffer_level, 
                proportions
            )
            
            # Update previous quality for next iteration
            self._update_previous_quality(tile_info, decision)
            
            return decision
            
        except gp.GurobiError as e:
            print(f"Gurobi Error: {e}")
            # Fallback to baseline decision with lowest quality
            decision = self._fallback_decision(tile_groups, tile_info)
            # Update previous quality even for fallback decision
            self._update_previous_quality(tile_info, decision)
            return decision
    
    def _fallback_decision(self, tile_groups, tile_info=None):
        """
        Fallback decision when optimization fails.
        Assigns the lowest quality (index 0) for each component of each tile.
        
        Args:
            tile_groups: Dictionary of tile_id -> Tile objects (or None)
            tile_info: Optional tile_info dict for extracting component names
            
        Returns:
            Decision dictionary: tile_id -> {component: 0}
        """
        decision = {}
        for tile_id, tile in tile_groups.items():
            decision[tile_id] = {}
            # If tile is None, use tile_info to get component names
            if tile is None and tile_info and tile_id in tile_info:
                # Extract components from tile_info
                for comp in tile_info[tile_id]['components'].keys():
                    decision[tile_id][comp] = 0
            elif tile is None:
                # Last resort: the four V3C components the MPD parser emits
                decision[tile_id] = {'atlas': 0, 'occp': 0, 'geom': 0, 'attr': 0}
            else:
                # Assign lowest quality (index 0) for each component
                for comp in tile.component_options.keys():
                    decision[tile_id][comp] = 0
        
        return decision
    
    def _update_previous_quality(self, tile_info, decision):
        """
        Update previous quality levels for smoothing constraint.
        
        Args:
            tile_info: Dictionary of tile information
            decision: Current decision dictionary (tile_id -> {component: rep_idx})
        """
        for tile_id, tile_data in tile_info.items():
            if tile_id in decision:
                for comp in tile_data['components'].keys():
                    if comp in decision[tile_id]:
                        # Store as (tile_id, component) -> quality_level
                        self.previous_quality[(tile_id, comp)] = decision[tile_id][comp]
    
    def _assign_tile_priorities(self, tile_groups, proportions):
        """Assign priority level (0-4) to each tile based on FoV fraction.
        
        Priority 0: Highest priority (FoV)
        Priority 1: High priority (near FoV)
        Priority 2: Medium priority (Occluded FoV)
        Priority 3: Low priority (Out FoV)
        Priority 4: Lowest priority (Occluded and Out FoV)
        
        Args:
            tile_groups: Dictionary of tiles
            proportions: Dictionary of FoV fractions for each tile
            
        Returns:
            Dictionary mapping tile_id to priority level (0-4)
        """
        # Sort tiles by FoV fraction
        tiles_with_fov = [(tid, proportions.get(tid, 0)) for tid in tile_groups.keys()]
        tiles_sorted = sorted(tiles_with_fov, key=lambda x: x[1], reverse=True)
        
        priorities = {}
        n_tiles = len(tiles_sorted)
        
        # Distribute tiles into 5 priority groups
        # Approximately equal distribution, but can be customized
        for idx, (tile_id, fov_frac) in enumerate(tiles_sorted):
            if fov_frac > 0.8:
                priority = 0  # Highest - strong FoV presence
            elif fov_frac > 0.5:
                priority = 1  # High - good FoV presence
            elif fov_frac > 0.2:
                priority = 2  # Medium - partial FoV presence
            elif fov_frac > 0:
                priority = 3  # Low - marginal FoV presence
            else:
                priority = 4  # Lowest - no FoV presence
            
            priorities[tile_id] = priority
        
        return priorities
    
    def _extract_tile_info(self, tile_groups, proportions):
        """Extract and organize tile information for optimization."""
        tile_info = {}
        
        # Assign priorities to all tiles
        tile_priorities = self._assign_tile_priorities(tile_groups, proportions)
        
        for tile_id, tile in tile_groups.items():
            priority_level = tile_priorities[tile_id]
            tile_data = {
                'tile_id': tile_id,
                'components': {},
                'priority': priority_level,
                'weight': self.priority_weights[priority_level],
                'in_fov': proportions.get(tile_id, 0) > 0,
                'fov_fraction': proportions.get(tile_id, 0)
            }
            
            for comp, reps in tile.component_options.items():
                # Sort representations by quality/size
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
                        'quality': rep.rep_idx,  # Use rep_idx as quality level
                        'duration': rep.duration_s
                    }
                    comp_data['reps'].append(rep_data)
                
                tile_data['components'][comp] = comp_data
            
            # # Print tile_data for debugging
            # print(f"\nTile {tile_id} data:")
            # print(f"  Priority: {tile_data['priority']}, Weight: {tile_data['weight']:.2f}")
            # print(f"  In FoV: {tile_data['in_fov']}, FoV Fraction: {tile_data['fov_fraction']:.3f}")
            # print(f"  Components: {list(tile_data['components'].keys())}")
            # for comp, comp_data in tile_data['components'].items():
            #     print(f"    {comp}: {len(comp_data['reps'])} representations")
            #     for rep in comp_data['reps']:
            #         print(f"      rep_idx={rep['rep_idx']}, quality={rep['quality']}, size={rep['size_bits']:.0f} bits")
            
            tile_info[tile_id] = tile_data
        
        return tile_info
    
    def _solve_optimization(self, tile_info, bandwidth, buffer_level, proportions):
        """Solve the QoE-Opt model using Gurobi."""
        # Create Gurobi model
        model = gp.Model("QoE-Opt")
        model.setParam('OutputFlag', 1 if self.verbose else 0)
        model.setParam('TimeLimit', self.time_limit)
        
        # Decision variables: x[tile_id, component, rep_idx]
        x = {}
        
        # Create variables for each tile, component, and quality level
        for tile_id, tile_data in tile_info.items():
            for comp, comp_data in tile_data['components'].items():
                for rep in comp_data['reps']:
                    var_name = f"x_{tile_id}_{comp}_{rep['rep_idx']}"
                    x[tile_id, comp, rep['rep_idx']] = model.addVar(
                        vtype=GRB.BINARY, 
                        name=var_name
                    )
        
        # Objective: Maximize weighted quality
        obj_expr = gp.LinExpr()
        for tile_id, tile_data in tile_info.items():
            weight = tile_data['weight']
            for comp, comp_data in tile_data['components'].items():
                for rep in comp_data['reps']:
                    quality = rep['quality']
                    obj_expr += weight * quality * x[tile_id, comp, rep['rep_idx']]
        
        model.setObjective(obj_expr, GRB.MAXIMIZE)
        
        # Constraint (1): Each tile-component gets exactly one quality level
        # sum_j x_ij = 1 for each component
        for tile_id, tile_data in tile_info.items():
            for comp, comp_data in tile_data['components'].items():
                constr_expr = gp.LinExpr()
                for rep in comp_data['reps']:
                    constr_expr += x[tile_id, comp, rep['rep_idx']]
                model.addConstr(constr_expr == 1, 
                            f"one_quality_{tile_id}_{comp}")
        
        # Constraint (2): Atlas quality = Occupancy quality
        # sum_j j * x_ij^A = sum_k k * x_ik^O for all tiles
        for tile_id, tile_data in tile_info.items():
            components = tile_data['components']
            atlas_rep_idx = gp.LinExpr()
            occupancy_rep_idx = gp.LinExpr()
            
            for rep in components['atlas']['reps']:
                atlas_rep_idx += rep['rep_idx'] * x[tile_id, 'atlas', rep['rep_idx']]
            
            for rep in components['occp']['reps']:
                occupancy_rep_idx += rep['rep_idx'] * x[tile_id, 'occp', rep['rep_idx']]
            
            model.addConstr(atlas_rep_idx == occupancy_rep_idx,
                        f"atlas_eq_occupancy_{tile_id}")
        
        # Constraint (3): Attribute quality >= Geometry quality
        # sum_m m * x_im^T >= sum_l l * x_il^G for all tiles
        for tile_id, tile_data in tile_info.items():
            components = tile_data['components']
            attribute_rep_idx = gp.LinExpr()
            geometry_rep_idx = gp.LinExpr()
        
            
            for rep in components['attr']['reps']:
                attribute_rep_idx += rep['rep_idx'] * x[tile_id, 'attr', rep['rep_idx']]
            
            for rep in components['geom']['reps']:
                geometry_rep_idx += rep['rep_idx'] * x[tile_id, 'geom', rep['rep_idx']]
            
            model.addConstr(attribute_rep_idx >= geometry_rep_idx,
                        f"attribute_ge_geometry_{tile_id}")
        
        # Constraint (4): Attribute - Geometry <= 2
        # sum_m m * x_im^T - sum_l l * x_il^G <= 2 for all tiles
        for tile_id, tile_data in tile_info.items():
            components = tile_data['components']
            attribute_rep_idx = gp.LinExpr()
            geometry_rep_idx = gp.LinExpr()
            
            for rep in components['attr']['reps']:
                attribute_rep_idx += rep['rep_idx'] * x[tile_id, 'attr', rep['rep_idx']]
            
            for rep in components['geom']['reps']:
                geometry_rep_idx += rep['rep_idx'] * x[tile_id, 'geom', rep['rep_idx']]
            
            model.addConstr(attribute_rep_idx - geometry_rep_idx <= 2,
                        f"attribute_geometry_diff_{tile_id}")
        
        # Constraint (5): Quality threshold per tile based on priority
        # (sum_j j*x_ij^A + sum_k k*x_ik^O + sum_l l*x_il^G + sum_m m*x_im^T) <= Q^t_i
        # Higher priority tiles get higher quality thresholds
        for tile_id, tile_data in tile_info.items():
            components = tile_data['components']
            priority = tile_data['priority']
            
            # Set quality threshold based on priority level
            # Priority 0-1: No limit (highest priority)
            # Priority 2-4: Progressive limits based on priority
            if priority <= 1:
                quality_threshold = float('inf')  # No limit for highest priorities
            else:
                # For lower priorities, limit total quality
                max_quality_per_comp = max(
                    max(rep['quality'] for rep in comp_data['reps'])
                    for comp_data in components.values()
                )
                # Priority 2: 70%, Priority 3: 50%, Priority 4: 30%
                quality_ratio = {2: 0.7, 3: 0.5, 4: 0.3}
                quality_threshold = len(components) * (max_quality_per_comp * quality_ratio[priority])
            
            if quality_threshold < float('inf'):
                total_quality = gp.LinExpr()
                for comp, comp_data in components.items():
                    for rep in comp_data['reps']:
                        total_quality += rep['quality'] * x[tile_id, comp, rep['rep_idx']]
                
                model.addConstr(total_quality <= quality_threshold,
                            f"quality_threshold_{tile_id}")
        
        # Constraint (6): Smoothing factor for FoV tiles
        # |Q'_i - sum_j q_j * x_ij| <= SF
        for tile_id, tile_data in tile_info.items():
            if tile_data['in_fov']:
                for comp in tile_data['components'].keys():
                    # Get previous quality
                    prev_quality = self.previous_quality.get((tile_id, comp), None)
                    
                    if prev_quality is not None:
                        comp_data = tile_data['components'][comp]
                        quality_expr = gp.LinExpr()
                        for rep in comp_data['reps']:
                            quality_expr += rep['quality'] * x[tile_id, comp, rep['rep_idx']]
                        
                        # |Q'_i - sum_j q_j * x_ij| <= SF
                        # Implemented as two constraints:
                        model.addConstr(
                            prev_quality - quality_expr <= self.smoothing_factor,
                            f"smooth_upper_{tile_id}_{comp}"
                        )
                        model.addConstr(
                            quality_expr - prev_quality <= self.smoothing_factor,
                            f"smooth_lower_{tile_id}_{comp}"
                        )
        
        # Constraint (7): Total bitrate constraint
        # sum_{i,c,j} b_icj * x_icj <= BW * T_s
        total_size_expr = gp.LinExpr()
        segment_duration = 1.0
        for tile_id, tile_data in tile_info.items():
            for comp, comp_data in tile_data['components'].items():
                segment_duration = comp_data['segment_duration']
                for rep in comp_data['reps']:
                    total_size_expr += rep['size_bits'] * x[tile_id, comp, rep['rep_idx']]
        
        # Total bitrate should not exceed available bandwidth
        model.addConstr(total_size_expr <= bandwidth * segment_duration,
                    "bandwidth_constraint")
        
        # Constraint (8): Buffer safety constraint
        # BT <= max(BL - sum(Sizes)/BW, 0) + T_s
        # Rearranged: BL - sum(Sizes)/BW + T_s >= BT
        if bandwidth > 0:
            download_time_expr = total_size_expr / bandwidth
            remaining_buffer = buffer_level - download_time_expr + segment_duration
            model.addConstr(
                remaining_buffer >= self.buffer_threshold,
                "buffer_safety"
            )
        
        # Optimize
        model.write('model.lp')
        model.optimize()
        
        # Extract solution
        decision = {}
        if model.status == GRB.OPTIMAL or model.status == GRB.TIME_LIMIT:
            for tile_id, tile_data in tile_info.items():
                decision[tile_id] = {}
                for comp, comp_data in tile_data['components'].items():
                    # Find selected quality level
                    for rep in comp_data['reps']:
                        if x[tile_id, comp, rep['rep_idx']].X > 0.5:
                            decision[tile_id][comp] = rep['rep_idx']
                            break
                    # Fallback if no solution found
                    if comp not in decision[tile_id]:
                        decision[tile_id][comp] = 0
        else:
            # If no solution found, use fallback with lowest quality for all tiles
            self.logger.warning(f"Gurobi optimization failed with status {model.status}. Using fallback decision.")
            decision = self._fallback_decision({tid: None for tid in tile_info.keys()}, tile_info)
        
        return decision