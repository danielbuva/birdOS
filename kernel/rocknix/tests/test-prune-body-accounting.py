#!/usr/bin/env python3
"""AE5/AA5: real inventory + read-only measure of ordinary proposed paths."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
ROCK=ROOT/"kernel/rocknix"
with tempfile.TemporaryDirectory(prefix="bird-prune-body-") as temp:
    at=Path(temp)
    tree=at/"tree";tree.mkdir()
    body=b"Original fixture body\n"*128
    for name in ("first","copy"):
        (tree/name).write_bytes(body)
    os.link(tree/"first",tree/"second")
    inventory=at/"inventory.tsv"
    original=subprocess.check_output([sys.executable,"-B",ROCK/"inventory-rootfs.py",tree])
    inventory.write_bytes(original)
    policy=at/"policy.tsv"
    for omit,logical,unique in ((["first"],1,0),(["second"],1,0),
                                (["first","second"],2,1),(["copy"],1,1),
                                (["first","copy"],2,1),(["first","second","copy"],3,2)):
        policy.write_text("keep-core\tgambatte\n"+"".join(f"prune\t{name}\n" for name in omit))
        data=subprocess.check_output([sys.executable,"-B",ROCK/"system-prune.py","measure",inventory,policy],text=True)
        result={row[0]:tuple(map(int,row[1:])) for row in (l.split("\t") for l in data.splitlines())}
        size=len(body)
        assert result=={"system-file-bytes":(3*size,3),
                        "pruned-file-bytes":(logical*size,logical),
                        "kept-file-bytes":((3-logical)*size,3-logical),
                        "system-unique-file-body-bytes":(2*size,2),
                        "pruned-unique-file-body-bytes":(unique*size,unique),
                        "kept-unique-file-body-bytes":((2-unique)*size,2-unique)},result
        assert subprocess.check_output([sys.executable,"-B",ROCK/"inventory-rootfs.py",tree])==original
print("PASS six ordinary inventory projections; retained aliases keep their bodies, equal independent copies count separately; tree unchanged")
