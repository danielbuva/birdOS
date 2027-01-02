# CE — chooser append-only identity table membership

`configurator/build-codes.py` previously made repeated linear membership
queries against the retained code list. With the current catalog the items
list has 430 entries and 358 requested identities, requiring 67,895 list
positions to be compared (sum of existing zero-based positions + 1).
A temporary set is used only for lists larger than 32; presets/roots keep
the old tiny-list path, and the old list still determines the ordered output.
No reordering, deduplication of newly requested values, or number reuse.

Native cloud Python 3.12: five interleaved 1,000-call sample groups for the
real retained/requested item lists: median list stage 543.17 ms versus
19.30 ms with set construction and membership. This is host **generation**
work, not browser or handheld latency. Actual copied current code output
remains byte-identical, and one valid fictional new app must be appended
without renumbering any previously saved choice.

```
python3 -B kernel/rocknix/tests/test-conformance-configurator-codes.py
python3 -B configurator/build-codes.py --check
```

Both passed Jan 2 2027. No website deployment or live config changes; all
new code-file output stayed within disposable copied input directories.
