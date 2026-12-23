#!/usr/bin/env python3
"""Original above, ours below. usage: pairs.py ORIGINAL_DIR OURS.bgrx OUT.png frame..."""
import sys
import numpy as np
from PIL import Image
W, H = 720, 480
ref = np.memmap(sys.argv[1] + "/frames.rgba", np.uint8, "r").reshape(-1, H, W, 4)
our = np.memmap(sys.argv[2], np.uint8, "r").reshape(-1, H, W, 4)
fr = [int(x) for x in sys.argv[4:]]
out = np.concatenate([np.concatenate([ref[f - 1][:, :, :3], our[f - 1][:, :, 2::-1]]) for f in fr], axis=1)
Image.fromarray(out).resize((out.shape[1] // 2, out.shape[0] // 2)).save(sys.argv[3])
