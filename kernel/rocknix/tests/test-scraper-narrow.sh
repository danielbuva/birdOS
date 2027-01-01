#!/bin/sh
# Exercise the scraper itself and the files the menu reads at 640 pixels.
set -eu
cd "$(dirname "$0")"
unset BIRD_SCRAPER
KIT_W=640 KIT_H=480 exec python3 -B test-scraper.py Scraper.test_own_pictures \
    Scraper.test_clips Scraper.test_screenshots Scraper.test_screenshots_switched \
    Scraper.test_empty_library Scraper.test_back_with_unreadable_inputs Scraper.test_partial_worker_start
