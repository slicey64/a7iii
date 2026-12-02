"""Superseded by verify_10bit.py (test19 and test20)."""
import os, runpy, sys
sys.argv[0] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "verify_10bit.py")
runpy.run_path(sys.argv[0], run_name="__main__")
