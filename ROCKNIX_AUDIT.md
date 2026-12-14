# ROCKNIX compatibility

The historical audit recorded why the stock-root system retained a known
working distribution. The installed provider, reference build and isolated
experiments may now differ. Match the manifest before drawing conclusions.

| Question | Starting evidence |
| --- | --- |
| What was accepted? | [Active path](ACTIVE_PATH.md) and [past compatibility decisions](docs/history/ROCKNIX_AUDIT.md) |
| Which files ship together? | [Component sets](docs/COMPONENTS.md), the selected manifest and actual SYSTEM contents |
| What still depends on a vendor build? | [RetroArch recipe](tools/retroarch/README.md), SDK inputs, dynamic dependencies and runtime-loaded plugins |
| What must survive? | [Device contract](DEVICE_PROFILE.md), [persistent data](docs/DATA_V1.md) and [signed updates](docs/OFFLINE_UPDATE.md) |

For each path, identify upstream source, ROCKNIX patches, birdOS policy,
runtime consumers and recovery use. Inspect optional configurations too.
A direct KMS RetroArch session cannot establish what MPV, external display
users or kiosk ports need. Verify clean source builds and compare real
workloads before retiring a dependency. Follow the [active roadmap](ROADMAP.md).
