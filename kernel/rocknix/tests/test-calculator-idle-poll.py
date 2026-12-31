#!/usr/bin/env python3
"""X6: actual Calculator idle poll counts on an original fake panel."""
from app_idle_poll import ROOT,check_idle

check_idle([ROOT/"apps/calculator/calculator.c"])
