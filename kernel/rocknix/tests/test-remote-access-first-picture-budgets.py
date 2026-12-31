#!/usr/bin/env python3
"""V3: disabled Remote Access screen, no service or credential action."""
import os
from pathlib import Path
import sys
from app_first_picture_budget import ROOT,check_first_picture

headers=os.environ.get("BIRD_CRYPT_HEADERS")
if not headers or not (Path(headers)/"crypt.h").is_file():
    print("SKIP: matched ARM64 libcrypt development header required")
    sys.exit(77)
check_first_picture("remote-access",[Path(__file__).with_name("remote-access-first-picture-host.c")],
                    extra=["-I",ROOT/"tools/phone","-idirafter",headers])
