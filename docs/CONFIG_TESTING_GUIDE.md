# QoEOptABR Config-Based Testing Guide

This guide explains how to use configuration files to run multiple test scenarios for QoEOptABR.

## Quick Start

### List Available Tests
```bash
python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --list
```

### Run All Tests from Config
```bash
python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json
```

### Run Specific Tests
```bash
python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --test-names default_priority aggressive_priority
```

### Run a Comparison Group
```bash
python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --group "Priority Weight Comparison"
```

## Configuration File Format

The configuration file is in JSON format with the following structure:

```json
{
  "test_suite_name": "Name of your test suite",
  "description": "Description of what these tests cover",
  
  "test_scenarios": [
    {
      "name": "test_name",
      "description": "What this test does",
      "scenario": "medium",  // basic, medium, constrained, high_quality, all_visible, stress_test
      "abr_config": {
        "safety_factor": 0.9,
        "smoothing_factor": 2.0,
        "buffer_threshold": 2.0,
        "priority_weights": [1.0, 0.9, 0.7, 0.5, 0.3],
        "time_limit": 2.0,
        "verbose": false
      }
    }
  ],
  
  "comparison_groups": [
    {
      "group_name": "Group Name",
      "description": "What this group compares",
      "test_names": ["test1", "test2", "test3"]
    }
  ]
}
```

## Predefined Test Configurations

The `configs/qoeopt_test_config.json` includes 12 predefined test configurations:

### Individual Tests

1. **default_priority** - Default 5-priority configuration (baseline)
2. **aggressive_priority** - Strong FoV focus with aggressive differentiation
3. **conservative_priority** - Balanced quality across all tiles
4. **uniform_no_priority** - No prioritization (equal weights)
5. **bandwidth_constrained** - Low bandwidth scenario with aggressive priority
6. **high_quality_premium** - High bandwidth with minimal differentiation
7. **live_streaming** - Fast optimization for live streaming
8. **sports_gaming** - Fast head movements, moderate periphery
9. **educational** - Slower viewing, focus on FoV center
10. **mobile_vr** - Mobile VR with limited processing
11. **stress_test_aggressive** - Large-scale test with aggressive priority
12. **stress_test_uniform** - Large-scale test with uniform priority

### Comparison Groups

1. **Priority Weight Comparison** - Compare different priority configurations
2. **Network Conditions** - Compare under different bandwidth scenarios
3. **Use Case Scenarios** - Compare different streaming use cases
4. **Stress Tests** - Performance tests with different priorities

## Usage Examples

### Example 1: Compare Priority Weights
```bash
python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --group "Priority Weight Comparison"
```

This runs 4 tests with different priority weights on the same scenario to see the impact.

### Example 2: Test Network Conditions
```bash
python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --group "Network Conditions"
```

This compares performance under constrained, normal, and high-bandwidth conditions.

### Example 3: Run Specific Use Cases
```bash
python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --test-names live_streaming sports_gaming educational
```

This tests 3 specific use case scenarios.

### Example 4: Stress Testing
```bash
python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --group "Stress Tests"
```

This runs large-scale tests with 32 tiles.

## Creating Your Own Config

### Step 1: Copy the Template
```bash
cp configs/qoeopt_test_config.json my_custom_config.json
```

### Step 2: Modify Tests
Edit `my_custom_config.json` to add/modify tests:

```json
{
  "test_suite_name": "My Custom Tests",
  "description": "Testing custom scenarios",
  
  "test_scenarios": [
    {
      "name": "my_test",
      "description": "My custom test configuration",
      "scenario": "medium",
      "abr_config": {
        "safety_factor": 0.9,
        "smoothing_factor": 2.0,
        "buffer_threshold": 2.0,
        "priority_weights": [1.0, 0.85, 0.6, 0.3, 0.1],
        "time_limit": 2.0,
        "verbose": false
      }
    }
  ],
  
  "comparison_groups": [
    {
      "group_name": "My Comparison",
      "description": "Compare my custom configs",
      "test_names": ["my_test"]
    }
  ]
}
```

### Step 3: Run Your Config
```bash
python tests/test_qoeopt_standalone.py --config my_custom_config.json
```

## Available Scenarios

Each test can use one of these predefined scenarios:

| Scenario | Tiles | Qualities | Bandwidth | Description |
|----------|-------|-----------|-----------|-------------|
| basic | 4 | 4 | 10 Mbps | Simple test |
| medium | 8 | 5 | 15 Mbps | Medium complexity |
| constrained | 8 | 5 | 8 Mbps | Low bandwidth stress |
| high_quality | 16 | 5 | 50 Mbps | High bandwidth |
| all_visible | 8 | 5 | 20 Mbps | All tiles in FoV |
| stress_test | 32 | 7 | 30 Mbps | Performance test |

## Priority Weight Guidelines

The `priority_weights` array has 5 values corresponding to priority levels 0-4:

- **Priority 0** (FoV > 0.8): Center of FoV, highest importance
- **Priority 1** (FoV 0.5-0.8): Near FoV center, high importance
- **Priority 2** (FoV 0.2-0.5): FoV edge, medium importance
- **Priority 3** (FoV 0-0.2): Near FoV, low importance
- **Priority 4** (FoV = 0): Not visible, lowest importance

### Recommended Weight Ranges

```python
# Aggressive (focus on FoV center)
[1.0, 0.8, 0.5, 0.2, 0.05]

# Balanced (default)
[1.0, 0.9, 0.7, 0.5, 0.3]

# Conservative (better peripheral quality)
[1.0, 0.95, 0.85, 0.7, 0.5]

# Uniform (no prioritization)
[1.0, 1.0, 1.0, 1.0, 1.0]
```

## Output Format

When running tests, you'll see:

1. **Test Header**: Name, description, scenario, priority weights
2. **Progress**: Real-time progress of each test
3. **Results**: Detailed results for each tile and component
4. **Summary Table**: Overview of all test results with pass/fail status

Example output:
```
╔══════════════════════════════════════════════════════════════════════════════╗
║               QoEOptABR Config-Based Test Suite                              ║
╚══════════════════════════════════════════════════════════════════════════════╝

Test Suite: QoEOptABR Priority System Tests
Running comparison group: Priority Weight Comparison
Tests: default_priority, aggressive_priority, conservative_priority, uniform_no_priority

────────────────────────────────────────────────────────────────────────────────
Test 1/4: default_priority
Description: Default 5-priority configuration
Scenario: medium
Priority Weights: [1.0, 0.9, 0.7, 0.5, 0.3]
────────────────────────────────────────────────────────────────────────────────

[... test output ...]

╔══════════════════════════════════════════════════════════════════════════════╗
║                              Test Summary                                     ║
╚══════════════════════════════════════════════════════════════════════════════╝

Test Name                      Status     Scenario        Priority Weights
────────────────────────────────────────────────────────────────────────────────
default_priority               ✓ PASS     medium          [1.0, 0.9, 0.7, 0.5, 0.3]
aggressive_priority            ✓ PASS     medium          [1.0, 0.8, 0.5, 0.2, 0.05]
conservative_priority          ✓ PASS     medium          [1.0, 0.95, 0.85, 0.7, 0.5]
uniform_no_priority            ✓ PASS     medium          [1.0, 1.0, 1.0, 1.0, 1.0]
────────────────────────────────────────────────────────────────────────────────

Total: 4 | Passed: 4 | Failed: 0 | Errors: 0

🎉 All tests passed!
```

## Advanced Usage

### Running Subsets of Tests
```bash
# Run first 3 tests from a group
python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --test-names test1 test2 test3
```

### Combining with Command-Line Options
Note: When using `--config`, command-line priority weights are ignored (use config file instead).

### Batch Testing
Create a script to run multiple configs:
```bash
#!/bin/bash
for config in configs/*.json; do
    echo "Running $config..."
    python tests/test_qoeopt_standalone.py --config "$config"
done
```

## Troubleshooting

### Config File Not Found
```
ERROR: Config file not found: <path>
```
**Solution**: Check the path to your config file is correct.

### Invalid JSON
```
ERROR: Invalid JSON in config file: <error>
```
**Solution**: Validate your JSON using a JSON validator or IDE.

### Test Not Found
```
WARNING: Test 'test_name' not found in config
```
**Solution**: Check the test name matches exactly (case-sensitive).

### Group Not Found
```
ERROR: Comparison group 'group_name' not found
```
**Solution**: Use `--list` to see available groups.

## Best Practices

1. **Name tests descriptively**: Use clear names that indicate what's being tested
2. **Add descriptions**: Always include a description field for documentation
3. **Group related tests**: Use comparison groups to organize related tests
4. **Version control configs**: Keep configs in git to track changes
5. **Document custom configs**: Add comments explaining custom weight choices
6. **Start simple**: Begin with small test sets and expand gradually
7. **Use consistent scenarios**: Compare similar scenarios for fair comparisons

## See Also

- [PRIORITY_SYSTEM.md](PRIORITY_SYSTEM.md) - Understanding the 5-priority system
- [PRIORITY_VISUAL_GUIDE.md](PRIORITY_VISUAL_GUIDE.md) - Visual diagrams
- [priority_configs.py](priority_configs.py) - Python configuration presets
- [test_priority_qoeopt.py](test_priority_qoeopt.py) - Priority assignment tests
