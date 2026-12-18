# Add to my card handoff

**Verified (cloud host):** The [configurator](../site/index.html) imports a
schema-1 `BIRD/bird-config.json` and checks the release, known options,
dependencies and option-to-provider mapping against the catalog. Add mode
uses that file's selections, not today's preset, as its base. It fetches only
new provider IDs from the same-origin pack listing and verifies size and
SHA-256 before writing the merged config and new packs into a ZIP. Unchanged
choices sharing a provider do not require another download. Compatible display
preferences carry forward. A missing, stale or incompatible listing can
prevent pack delivery; a plan-only ZIP is not an update.

Run the offline browser regression with:

    ./run-host-tests.sh add-to-card

It opens the real configurator against synthetic assets, exports an add-on, then
imports the exported config for a second add-on. It checks the exact requested
provider, verifies the retained configs are not reset, and checks that adding
Movies after Music does not fetch their shared MPV pack again.

**Needs-owner-review:** A config records intended choices; it does not prove
the matching archives exist on a physical card. The browser does not write the
card or grant permission to install. Do not treat the ZIP or a same-origin
checksum as a signed installer. Keep verified activation and recovery at the
[offline update boundary](OFFLINE_UPDATE.md). On a supported device, confirm
the installed release and selected routes, add and launch the requested
component, then verify existing settings and saves. No physical card or live
Pages deployment was used for this check.
