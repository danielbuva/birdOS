# Fictional save write witness (host)

Run from the repository root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-save-writes.py
```

The producer is an original standalone program using ordinary file writes,
same-directory rename, shared writable mapping, and buffered writes followed
by a completed flush. Each method starts with a 16 KiB fictional file, writes
the same data, writes changed data, repeats that changed data, then writes the
initial data. A separate process reads every completed result and compares
every byte to an independently computed modular-addition sequence, and checks
a sibling settings file and directory entries. A separate read-only classifier
recognizes only the two exact authored generations, and reports an unknown
generation for any other byte sequence. The test exercises both recognized
generations after each ordinary completed write. The classifier never repairs
or rewrites a file; it is intended only for this fictional format.
No real saves are used.

Public API references: [Linux write](https://man7.org/linux/man-pages/man2/write.2.html),
[rename](https://man7.org/linux/man-pages/man2/rename.2.html),
[mmap](https://man7.org/linux/man-pages/man2/mmap.2.html),
[msync](https://man7.org/linux/man-pages/man2/msync.2.html),
[fsync](https://man7.org/linux/man-pages/man2/fsync.2.html).

This is an ordinary completed-write host test, not a crash, cut, filesystem
recovery, save-loss, or media-durability test. It cannot establish whether
an emulator actually uses these methods, whether a card persists cached data,
or whether a real handheld retains saves during power loss. Those answers
remain separate.
