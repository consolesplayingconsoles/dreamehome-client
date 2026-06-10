#!/usr/bin/env python3
"""Launcher for the cleaning-routes exporter.

Real logic lives in dreamehome.commands.routes_main (also exposed as the
`dreame-routes` console script once the package is installed).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dreamehome.commands import routes_main

if __name__ == "__main__":
    raise SystemExit(routes_main())
