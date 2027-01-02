#!/usr/bin/env python3
"""BC1 coverage of the generated public catalog's external reference set."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
catalog = json.loads((ROOT / "site/catalog.json").read_text())
folders = [row["folder"] for row in catalog["options"] if "folder" in row]
assert folders and len(folders) == len(set(folders))
references = ROOT / "docs/reference/systems"
index = (references / "README.md").read_text()
for folder in folders:
    page = references / (folder.lower() + ".md")
    assert page.is_file(), folder
    assert f"({page.name})" in index, folder
    assert "https://" in page.read_text(), f"No cited public source: {folder}"
print(f"PASS {len(folders)} generated catalog folders have indexed source reference pages")
