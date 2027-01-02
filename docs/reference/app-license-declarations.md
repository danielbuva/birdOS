# App licenses: declaration inventory

**Host / declaration evidence only; not permission to publish.**
The [source-offer page](../ALPHA_SOURCE_OFFER.md) and
`tools/system/release-license-inventory.py` cover the SYSTEM locks and legal-info.
The app store has a separate inventory in [list.tsv](../../tools/apps/list.tsv)
and each app's `app.tsv` / `upstream.tsv`. The companion read-only command joins
these without building or downloading:

```sh
python3 -B tools/apps/license-inventory.py
python3 -B kernel/rocknix/tests/test-app-license-inventory.py
```

The report lists declared app-level licenses/source addresses, birdOS revision
where its repository is the named source, upstream versions and immutable
pins, ordered declared patches, notice recipe references, and each separately
pinned extra download. License filenames are kept as evidence, not substituted
for the actual license text. The Guide's separate embedded build is included,
since it is not in the app-store list. The report excludes themes, SYSTEM,
transitive dependencies not listed by the recipes, and optional user content.

`python3 -B tools/apps/license-inventory.py --check` emits the same report but
exits 1 if any named declaration gaps remain. It is **not** a build/release
gate; the actual packages, their license files, and exact corresponding
source have to be checked separately. The report never marks publication
ready, even if its declaration list is complete.

At this cloud checkpoint there are 26 listed, five held and one embedded app,
41 declared upstream inputs (37 with matched notice references; four require
specific review) and three additional held-app downloads. There are 18 named
review items in total. Examples are the exact Scraper picture-index snapshots,
the Ubuntu and Go module inventories, generated Vulkan dependency material,
the binary-only SunVox distribution terms and distinct licenses/notices for
the optional model downloads. These are absent or unverified **declarations**,
not an assertion of a license violation or absence of every actual notice.

No source archives, app assets, notices, packages or devices were acquired
or examined in this check. A future build should match each declared notice
to the actual nonempty text shipped, its upstream license, the exact source
and build recipe, and transitive dependencies. The existing
`test-part-license-declarations.py` independently passed its 79 SYSTEM
part declarations and integrated arq_gba group; it is a separate scope.
