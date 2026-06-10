#!/usr/bin/env python3
"""Launcher for the live-state probe (READ-ONLY).

Real logic lives in dreamehome.commands.probe_main (also exposed as the
`dreame-probe` console script once the package is installed).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dreamehome.commands import probe_main

if __name__ == "__main__":
    raise SystemExit(probe_main())
