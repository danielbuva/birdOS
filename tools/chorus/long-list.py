#!/usr/bin/env python3
"""tools/look/demo.py with a Game Boy Advance list long enough to page, jump by letter and spin.
usage: long-list.py OUT [SCRIPT]"""
import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("look_demo", ROOT / "tools/look/demo.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)
demo.GAMES["GBA"] += [name.strip() for name in """Alder Run,Amber Kite,Aspen Vale,Basalt Knight,
Beacon Nine,Bramble Court,Cinder Path,Cloud Ferry,Coral Engine,Dawn Patrol,Delta Lark,Dune Runner,
Echo Mill,Elder Stone,Fable Yard,Fern Gully,Finch Racer,Flint Harbor,Gale Force,Glass Orchard,
Granite Saga,Harbor Lights,Hollow Crown,Iron Meadow,Ivory Tide,Jade Comet,Juniper Jump,Kestrel Drift,
Lark Ascent,Linden Gate,Maple Circuit,Marble Quest,Meadow Kart,Nimbus,North Signal,Oak and Ember,
Opal Depths,Peak Runner,Pine Mystery,Quartz Arena,Quill Story,Raven Loop,River Song,Salt Road,
Silver Wren,Slate Fortress,Sorrel Sky,Thistle Town,Thunder Vale,Umber Trail,Vale of Reeds,
Violet Engine,Willow Dash,Winter Post,Yarrow,Zephyr""".split(",")]
sys.argv[1:1] = ["chorus"]
demo.main()
