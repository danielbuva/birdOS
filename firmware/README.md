# Firmware tools

Host tools for the launcher artwork, themes, card identity and checks. The
stock ROCKNIX card updater and loader installers were retired on 2026-12-20
(last source at commit `fc41e3c`). Contracts are in
[ACTIVE_PATH.md](../ACTIVE_PATH.md) and [DEV_WORKFLOW.md](../DEV_WORKFLOW.md).

| Tool | Purpose |
| --- | --- |
| [migrate-bird-namespace.py](migrate-bird-namespace.py) | Prepare, commit, inspect or roll back the canonical namespace. See [recovery](../docs/DATA_V1.md#removal-restore-and-migration-boundaries) |
| [check-fat-names.py](check-fat-names.py) | Read-only check for duplicate FAT short names |
| [generate-launcher-bootlogo.py](generate-launcher-bootlogo.py) | Launcher wallpaper assets and their contract |

Card tools check the same card identity and share one host lock. The lock
does not make FAT metadata durable across power loss.
