#!/usr/bin/env python3
"""The made-up box art of fantail's card. usage: card.py STORAGE"""
import pathlib
import runpy

runpy.run_path(str(pathlib.Path(__file__).resolve().parents[1] / "fantail/card.py"), run_name="__main__")
