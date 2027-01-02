# Ordinary cross-version Notes round trip (BA3)

Run from the checkout root:

```sh
python3 -B kernel/rocknix/tests/test-conformance-notes-roundtrip.py
```

The test builds the actual public Notes program in the current source
and the earlier pinned source `927bb4fd454e49d5fad4b26cc6b837e856fd1b50`.
The historical adapter exports only its build inputs to a disposable
folder; no alternate Git branch or commercial content is used.

For each direction (earlier writer then current writer, current writer
then earlier writer), start with a blank fictional title, add the note
`11` using ordinary keyboard buttons, then read it with the other
program. The other program adds the note `1`; the complete file is
`11\n1\n`. Both releases can view both notes, their two detail screens
differ, and leaving preserves the exact file. No private symbol or
cross-build pixel-identical layout is required.

**Host verified:** both directions ran successfully. This covers normal
completed writes, not interruption at a write step, and establishes
no claim about recovery, durability across power loss, actual saved
data, emulator-state compatibility or a physical card.
