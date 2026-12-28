#!/usr/bin/env python3
"""/init for a start whose first steps bird-early-init.c has done. From bird_console() on nothing is changed."""
from pathlib import Path
import sys


def continuation(shell):
    def once(old, new):
        nonlocal shell
        if shell.count(old) != 1:
            raise ValueError(f"expected one startup anchor: {old}")
        shell = shell.replace(old, new)

    once('if /opt/bird/bird-early-fifo; then', '''BIRD_NATIVE_STAGE=
if [ "${1:-}" = --bird-native-ready ]; then
  BIRD_NATIVE_STAGE=ready
  shift
fi
if [ -n "$BIRD_NATIVE_STAGE" ]; then
  BIRD_FRESH_FIFO=yes
elif /opt/bird/bird-early-fifo; then''')
    once('echo 1 >/sys/kernel/rcu_expedited || :',
         '[ "$BIRD_NATIVE_STAGE" = ready ] || echo 1 >/sys/kernel/rcu_expedited || :')
    old = r'''printf "\033[H\033[J\033[?25l"
if [ -f /sys/devices/virtual/graphics/fbcon/cursor_blink ]; then
  echo 0 >/sys/devices/virtual/graphics/fbcon/cursor_blink
fi'''
    once(old, 'if [ "$BIRD_NATIVE_STAGE" != ready ]; then\n' + old + '\nfi')
    once('bird_start init-start\nunset BIRD_FRESH_FIFO',
         '[ "$BIRD_NATIVE_STAGE" = ready ] || bird_start init-start\nunset BIRD_FRESH_FIFO\nunset BIRD_NATIVE_STAGE')
    return shell


if __name__ == '__main__':
    source, output = map(Path, sys.argv[1:])
    output.write_text(continuation(source.read_text()))
    output.chmod(0o755)
