#!/bin/bash
# Example commands for using QoEOptABR config-based testing

echo "=========================================="
echo "QoEOptABR Config Testing Examples"
echo "=========================================="
echo ""

echo "1. List all available tests and groups:"
echo "   python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --list"
echo ""

echo "2. Run all tests from config file:"
echo "   python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json"
echo ""

echo "3. Run specific comparison group:"
echo "   python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --group \"Priority Weight Comparison\""
echo ""

echo "4. Run specific tests by name:"
echo "   python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --test-names default_priority aggressive_priority"
echo ""

echo "5. Compare network conditions:"
echo "   python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --group \"Network Conditions\""
echo ""

echo "6. Test different use cases:"
echo "   python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --group \"Use Case Scenarios\""
echo ""

echo "7. Run stress tests:"
echo "   python tests/test_qoeopt_standalone.py --config configs/qoeopt_test_config.json --group \"Stress Tests\""
echo ""

echo "8. Run single test scenario (command-line mode, no config):"
echo "   python tests/test_qoeopt_standalone.py --scenario medium --priority-weights 1.0 0.9 0.7 0.5 0.3"
echo ""

echo "=========================================="
echo "To execute any example, copy the command and run it"
echo "=========================================="
