#!/bin/bash
# Example pytest commands for running the retirement planning test suite

echo "=== Retirement Planning Test Suite ==="
echo ""

# 1. Run all tests
echo "1. Run all tests:"
echo "   pytest tests/"
echo ""

# 2. Run with verbose output
echo "2. Run with verbose output:"
echo "   pytest tests/ -v"
echo ""

# 3. Run specific test file
echo "3. Run specific test file:"
echo "   pytest tests/test_tax_engine.py"
echo "   pytest tests/test_simulator.py"
echo "   pytest tests/test_withdrawal_strategies.py"
echo ""

# 4. Run specific test class
echo "4. Run specific test class:"
echo "   pytest tests/test_tax_engine.py::TestFederalTaxCalculation"
echo "   pytest tests/test_social_security.py::TestAIMECalculation"
echo ""

# 5. Run specific test
echo "5. Run specific test:"
echo "   pytest tests/test_tax_engine.py::TestFederalTaxCalculation::test_simple_bracket_single"
echo ""

# 6. Run tests matching pattern
echo "6. Run tests matching pattern:"
echo "   pytest tests/ -k rmd            # All RMD tests"
echo "   pytest tests/ -k inflation      # All inflation tests"
echo "   pytest tests/ -k vectorized     # All vectorized tests"
echo ""

# 7. Run with coverage report
echo "7. Run with coverage report:"
echo "   pytest tests/ --cov=retire --cov-report=html"
echo "   # Then open: htmlcov/index.html"
echo ""

# 8. Run in parallel (faster)
echo "8. Run in parallel (requires pytest-xdist):"
echo "   pytest tests/ -n auto"
echo ""

# 9. Run and stop on first failure
echo "9. Stop on first failure:"
echo "   pytest tests/ -x"
echo ""

# 10. Run last failed tests only
echo "10. Run last failed tests only:"
echo "    pytest tests/ --lf"
echo ""

# 11. Run with detailed output
echo "11. Run with detailed output:"
echo "    pytest tests/ -vv"
echo ""

# 12. Run and show print statements
echo "12. Show print statements:"
echo "    pytest tests/ -s"
echo ""

# 13. Run and drop into debugger on failure
echo "13. Drop into debugger on failure:"
echo "    pytest tests/ --pdb"
echo ""

# 14. Run specific tests by mark (if markers are added)
echo "14. Run by mark (example):"
echo "    pytest tests/ -m slow           # If slow marker is defined"
echo "    pytest tests/ -m 'not slow'     # Skip slow tests"
echo ""

# 15. Generate JUnit XML report (for CI/CD)
echo "15. Generate JUnit XML report:"
echo "    pytest tests/ --junit-xml=report.xml"
echo ""

# 16. Show test durations
echo "16. Show slowest tests:"
echo "    pytest tests/ --durations=10"
echo ""

# 17. Collect tests without running
echo "17. Collect tests (don't run):"
echo "    pytest tests/ --collect-only"
echo ""

# 18. Run with coverage and exclude lines
echo "18. Coverage with branch coverage:"
echo "    pytest tests/ --cov=retire --cov-branch --cov-report=term-missing"
echo ""

# 19. Comprehensive test run (recommended for CI/CD)
echo "19. Comprehensive CI/CD run:"
echo "    pytest tests/ -v --cov=retire --cov-report=html --cov-report=term --junit-xml=report.xml"
echo ""

# 20. Quick smoke test
echo "20. Quick smoke test (run subset):"
echo "    pytest tests/test_models.py tests/test_tax_engine.py -v"
echo ""

echo "=== Installation Requirements ==="
echo ""
echo "Install pytest and plugins:"
echo "  pip install pytest pytest-cov pytest-xdist"
echo ""

echo "=== Test Statistics ==="
echo "  Run 'pytest tests/ --collect-only' for current counts"
echo ""
