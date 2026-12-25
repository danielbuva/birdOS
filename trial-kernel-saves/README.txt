P4b (docs/HANDHELD_CHECKS.md): what exfat-new-file.patch (main 73d2f2df) costs. Two kernels, the same but for that patch,
both with everything that is on for the build after 20. Each started build 18 in the emulator. Usual trial.py with --kernel.
  before, after, before, after: one start each, then in it: python3 p4b.py (on the unit, menu open, about a minute), keep the JSON.
  Then five starts each in turn: menu, storage, apps, shell, and the card check at the end.
Nothing should change. Tell me if a median differs by more than the spread, or load_while_saving's longest piece grows.

Second round: KERNEL-saves-before and -after in turn, five starts each, and in each start one p4b.py. Send every JSON line. A third kernel follows later.
Third round: before, after, deleted (exfat-deleted-name.patch c9b91de7, read by the supervisor), five each in turn, with the longer p4b.py.
Fourth round: the second form of exfat-deleted-name.patch (5c51407f on claude/project-thread-9o5xok). KERNEL-names-off and KERNEL-names-on, the same but for that patch, are
built on the Mac (kernel.sh, deleted_names=0 and 1) and lie in no branch. Five starts each in turn; menu, storage, apps, shell, then `python3 p4b.py` in each start.
In the first two starts of each kernel `python3 p4b.py long` instead: it waits for quiet, about four minutes more, volume and menu untouched.
In every start: dmesg | grep -i exfat (nothing new), and the card check at the end.
At the end once with each kernel: make 100 files in Bird/p4b-trial, sync, delete them, restart cleanly at once; time from the command to the next start's menu, then the card check.
