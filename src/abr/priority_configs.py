#!/usr/bin/env python3
"""
Example configurations for QoEOptABR with 5-priority system.

This file demonstrates various priority weight configurations for different
streaming scenarios.
"""

# ============================================================================
# Example 1: Default Configuration
# ============================================================================
# Balanced priority weights with smooth degradation
# Use case: General 360° video streaming
default_config = {
    'safety_factor': 0.9,
    'smoothing_factor': 2.0,
    'buffer_threshold': 2.0,
    'priority_weights': [1.0, 0.9, 0.7, 0.5, 0.3],
    'time_limit': 1.0,
    'verbose': False
}

# ============================================================================
# Example 2: Aggressive FoV Focus
# ============================================================================
# Strong differentiation between FoV center and periphery
# Use case: High-quality streaming with limited bandwidth
aggressive_config = {
    'safety_factor': 0.9,
    'smoothing_factor': 2.0,
    'buffer_threshold': 2.0,
    'priority_weights': [1.0, 0.8, 0.5, 0.2, 0.05],
    'time_limit': 1.0,
    'verbose': False
}

# ============================================================================
# Example 3: Conservative Differentiation
# ============================================================================
# Gentle quality degradation for better peripheral quality
# Use case: Exploratory viewing or high-bandwidth scenarios
conservative_config = {
    'safety_factor': 0.9,
    'smoothing_factor': 2.0,
    'buffer_threshold': 2.0,
    'priority_weights': [1.0, 0.95, 0.85, 0.7, 0.5],
    'time_limit': 1.0,
    'verbose': False
}

# ============================================================================
# Example 4: Bandwidth-Constrained
# ============================================================================
# Maximum differentiation to conserve bandwidth
# Use case: Low-bandwidth networks (e.g., mobile 3G/4G)
bandwidth_constrained_config = {
    'safety_factor': 0.85,  # More conservative bandwidth estimate
    'smoothing_factor': 3.0,  # Allow larger quality changes
    'buffer_threshold': 3.0,  # Higher buffer safety
    'priority_weights': [1.0, 0.7, 0.4, 0.15, 0.03],
    'time_limit': 1.0,
    'verbose': False
}

# ============================================================================
# Example 5: High-Bandwidth Premium
# ============================================================================
# Minimal differentiation for premium quality across viewport
# Use case: High-bandwidth networks (e.g., WiFi, 5G) with QoS guarantees
premium_config = {
    'safety_factor': 0.95,  # Aggressive bandwidth usage
    'smoothing_factor': 1.0,  # Strict quality stability
    'buffer_threshold': 1.5,  # Lower buffer requirement
    'priority_weights': [1.0, 0.98, 0.92, 0.85, 0.7],
    'time_limit': 1.0,
    'verbose': False
}

# ============================================================================
# Example 6: Uniform (No Prioritization)
# ============================================================================
# Equal treatment for all tiles regardless of FoV
# Use case: Testing, debugging, or when FoV prediction is unreliable
uniform_config = {
    'safety_factor': 0.9,
    'smoothing_factor': 2.0,
    'buffer_threshold': 2.0,
    'priority_weights': [1.0, 1.0, 1.0, 1.0, 1.0],
    'time_limit': 1.0,
    'verbose': False
}

# ============================================================================
# Example 7: Live Streaming
# ============================================================================
# Fast optimization with moderate prioritization
# Use case: Live 360° video streaming with low latency requirements
live_streaming_config = {
    'safety_factor': 0.88,  # Slightly conservative for live
    'smoothing_factor': 2.5,  # More flexible for network variability
    'buffer_threshold': 2.5,  # Higher safety margin
    'priority_weights': [1.0, 0.85, 0.65, 0.4, 0.2],
    'time_limit': 0.5,  # Faster optimization for low latency
    'verbose': False
}

# ============================================================================
# Example 8: Sports/Gaming
# ============================================================================
# Quick head movements expected, moderate peripheral quality
# Use case: Sports events, gaming, fast-action content
sports_config = {
    'safety_factor': 0.9,
    'smoothing_factor': 3.0,  # Allow quick adaptation to head movement
    'buffer_threshold': 2.0,
    'priority_weights': [1.0, 0.9, 0.75, 0.55, 0.35],  # Keep periphery decent
    'time_limit': 0.8,
    'verbose': False
}

# ============================================================================
# Example 9: Educational/Documentary
# ============================================================================
# Slower viewing, focus on FoV center
# Use case: Educational content, documentaries with detailed viewing
educational_config = {
    'safety_factor': 0.9,
    'smoothing_factor': 1.5,  # Strict quality stability
    'buffer_threshold': 2.0,
    'priority_weights': [1.0, 0.88, 0.65, 0.35, 0.15],
    'time_limit': 1.5,  # Allow more optimization time
    'verbose': False
}

# ============================================================================
# Example 10: Mobile VR
# ============================================================================
# Optimized for mobile devices with limited processing
# Use case: Mobile VR headsets (Oculus Quest, etc.)
mobile_vr_config = {
    'safety_factor': 0.85,  # Conservative for mobile networks
    'smoothing_factor': 2.0,
    'buffer_threshold': 3.0,  # Higher buffer for stability
    'priority_weights': [1.0, 0.8, 0.55, 0.25, 0.08],
    'time_limit': 0.6,  # Quick optimization for mobile CPU
    'verbose': False
}


# ============================================================================
# Usage Example
# ============================================================================
def create_abr_with_config(config_name='default'):
    """Create a QoEOptABR instance with the specified configuration.
    
    Args:
        config_name: Name of the configuration to use
                    ('default', 'aggressive', 'conservative', 'bandwidth_constrained',
                     'premium', 'uniform', 'live_streaming', 'sports', 'educational', 'mobile_vr')
    
    Returns:
        QoEOptABR instance configured with the specified settings
    """
    from abr.baselines import QoEOptABR
    
    configs = {
        'default': default_config,
        'aggressive': aggressive_config,
        'conservative': conservative_config,
        'bandwidth_constrained': bandwidth_constrained_config,
        'premium': premium_config,
        'uniform': uniform_config,
        'live_streaming': live_streaming_config,
        'sports': sports_config,
        'educational': educational_config,
        'mobile_vr': mobile_vr_config,
    }
    
    if config_name not in configs:
        raise ValueError(f"Unknown config: {config_name}. Available: {list(configs.keys())}")
    
    config = configs[config_name]
    
    return QoEOptABR(**config)


# ============================================================================
# Configuration Comparison
# ============================================================================
def print_config_comparison():
    """Print a comparison table of all configurations."""
    
    configs = {
        'Default': default_config,
        'Aggressive': aggressive_config,
        'Conservative': conservative_config,
        'Bandwidth Constrained': bandwidth_constrained_config,
        'Premium': premium_config,
        'Uniform': uniform_config,
        'Live Streaming': live_streaming_config,
        'Sports': sports_config,
        'Educational': educational_config,
        'Mobile VR': mobile_vr_config,
    }
    
    print("=" * 120)
    print("QoEOptABR Configuration Comparison")
    print("=" * 120)
    print()
    print(f"{'Config Name':<25} {'Priority Weights':<35} {'Safety':<8} {'Smooth':<8} {'Buffer':<8} {'Time':<8}")
    print("-" * 120)
    
    for name, config in configs.items():
        weights_str = str(config['priority_weights'])
        print(f"{name:<25} {weights_str:<35} {config['safety_factor']:<8.2f} {config['smoothing_factor']:<8.1f} {config['buffer_threshold']:<8.1f} {config['time_limit']:<8.1f}")
    
    print()
    print("Priority Weights: [P0, P1, P2, P3, P4] where P0=highest priority, P4=lowest")
    print()


if __name__ == '__main__':
    print_config_comparison()
    
    print()
    print("Example usage:")
    print()
    print("  # In your Prism experiment:")
    print("  from abr.priority_configs import create_abr_with_config")
    print()
    print("  # Create ABR with default config")
    print("  abr = create_abr_with_config('default')")
    print()
    print("  # Or with aggressive FoV focus")
    print("  abr = create_abr_with_config('aggressive')")
    print()
    print("  # Or with custom config")
    print("  from abr.baselines import QoEOptABR")
    print("  abr = QoEOptABR(priority_weights=[1.0, 0.9, 0.7, 0.5, 0.3])")
    print()
