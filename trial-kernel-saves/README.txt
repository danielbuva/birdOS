P4b (docs/HANDHELD_CHECKS.md): what exfat-new-file.patch (main 73d2f2df) costs. Two kernels, the same but for that patch,
both with everything that is on for the build after 20. Each started build 18 in the emulator. Usual trial.py with --kernel.
  before, after, before, after: one start each, then in it: python3 p4b.py (on the unit, menu open, about a minute), keep the JSON.
  Then five starts each in turn: menu, storage, apps, shell, and the card check at the end.
Nothing should change. Tell me if a median differs by more than the spread, or load_while_saving's longest piece grows.

Second round (coordinator's order): KERNEL-saves-before, -after, -deleted, in turn, five starts each, and in each start one p4b.py.
KERNEL-saves-deleted = after + exfat-deleted-name.patch (4d9297d2, not on main). It started build 18 in the emulator.
The question: does load_while_saving get slower? Send every JSON line. No separate timing of starts needed.
