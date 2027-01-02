# BA3: ordinary Shortcut settings roundtrips

The existing `shortcuts-minimum.txt` and `shortcuts-maximum.txt` samples
are original fictional controller choices; their meanings are in this
directory's README. No game is launched.

The native standalone app from pinned earlier revision
`927bb4fd454e49d5fad4b26cc6b837e856fd1b50` and from the current checkout
each act as writer and reader. The family test reuses the existing
external-program adapter. Each direction uses two separate copied
settings fixtures:

| Fixture | First writer's deliberate edit | Other writer's deliberate edit |
| --- | --- | --- |
| Minimum | Save is assigned Left while Hold remains Select | Load is assigned A, retaining the first choice |
| Maximum | Save takes X from Load; Load receives A | Load takes Y from Menu; Menu receives A |

The receiving app is first opened and left without editing, so the
previous writer's bytes must survive. Both deliberate writes check the
complete action-to-button map, not only the changed action. The first
writer then opens the result again without editing, and exact bytes
and semantics remain. Each sequence runs earlier→current→earlier and
current→earlier→current.

Run:

```sh
python3 -B kernel/rocknix/tests/test-conformance-settings-roundtrip.py
```

Linux, native C compiler and the pinned source revision in Git are
required. Missing prerequisites give an explicit skip. This verifies
completed ordinary edits only. It does not establish power cut
atomicity, save-state compatibility, device input behavior, or support
for every older build.
