# Firmware tools and card writers

Host tools used by the active build and deployment. Use
`./build-and-deploy.sh` rather than calling the updater directly. The
contracts are in [ACTIVE_PATH.md](../ACTIVE_PATH.md) and
[DEV_WORKFLOW.md](../DEV_WORKFLOW.md).

| Tool | Purpose |
| --- | --- |
| [mac-update-rocknix-stock-root-v6.sh](mac-update-rocknix-stock-root-v6.sh) | Stage, verify and activate a complete release |
| [mac-migrate-rocknix-ports.sh](mac-migrate-rocknix-ports.sh) | Resumable legacy Ports migration, run before deployment. Set `BIRD` and `DATA` for custom volume names |
| [migrate-bird-namespace.py](migrate-bird-namespace.py) | Prepare, commit, inspect or roll back the canonical namespace. See [recovery](../docs/DATA_V1.md#removal-restore-and-migration-boundaries) |
| [mac-install-bird-uboot.sh](mac-install-bird-uboot.sh) | Bounded U-Boot install and `--restore-baseline` host repair. It needs the complete expected 16 MiB prefix |
| [check-fat-names.py](check-fat-names.py) | Read-only check for duplicate FAT short names |

Card writers check the same card identity and share one host lock. The lock
does not make FAT metadata durable across power loss.

The muOS firmware, partition map, power key, brightness and clean-root
investigations are in the firmware history (`git show b9ba081:docs/history/FIRMWARE.md`).
