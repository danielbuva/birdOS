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

## Stage 1 ownership map

C/C packs1 is a working development reference. The promoted stock-root
release and the experimental roots are separate builds.

```mermaid
flowchart TD
    ROM[H700 ROM] --> SPL[SPL • live RAM and SD]
    SPL --> ATF[Trusted Firmware-A • EL3]
    ATF --> U[U-Boot • selected extlinux entry]
    U --> L[Linux 7.0.11 • board DT and modules]
    L --> E[Early initramfs • bird-early]
    E --> F[Launcher • framebuffer and H700 evdev]
    E --> V[Check release and storage]
    V --> S[Reference SYSTEM • systemd and udev]
    Sources[Pinned sources and board patches] -.-> Boot[BL31, SPL, U-Boot, Linux, early tools]
    Sources -.-> SDK[Buildroot • birdOS compiler, libc and sysroot]
    SDK -.-> Boot
    SDK -.-> Base[Candidate root • systemd, Mesa, audio and connectivity]
    SDK -.-> Apps[RetroArch, MPV, kiosk, KOReader and 35 cores]
    Compat[Hard-float SDK • RetroArch, 3 cores, Box86] -.-> Combined[Optional multilib SYSTEM]
    Base -.-> Network[NetworkManager owns IP • IWD owns association]
    Base -.-> BlueZ[BlueZ • persistent bonds and optional agent]
    BlueZ -.-> Audio[PipeWire server • shared A2DP encoders]
    Base -.-> Audio
    Base -.-> Combined
    Apps -.-> Combined
    Extras[Standalone clients, Box64 and pinned legacy binaries] -.-> Combined
    Boot -.-> Guest[Private FAT to PID 1 test]
    Base -.-> Guest
    Apps -.-> Guest
    Pages[Configurator selections] -.-> Split[35 core packs and shared MPV]
    Apps -.-> Split
    Split -.-> Lab[Private layout A • signed restart and repair]
    Base -.-> Lab
    Lab -.-> Guest
    Seed[Blank ext4 from board defaults] -.-> Guest
    Guest -.-> A
    Base -.-> Trial[Isolated hardware comparisons]
    Apps -.-> Trial
    S -->|live kernel services and sockets| Trial
    V --> D[Writable STORAGE and DATA]
    D --> C[Card catalog and settings]
    C --> F
    S --> A[Application contract • profiles and services]
    A --> R[Supervisor and scoped content runner]
    F -->|one selection| R
    D --> P[Verify selected provider pack on demand]
    R --> P
    P --> Settings[Game policy • cache or generate from overrides]
    Settings -.-> Policy[Source fallback and direct runner share save policy]
    Policy -.-> G
    Settings --> G[RetroArch • direct DRM and udev]
    Pad[H700 profile or full accessory and override scoring] --> G
    P --> M[MPV • bird-kiosk and bird-mpv-controls]
    R --> K[Full installs • shared kiosk for ports and KOReader]
    G -->|ALSA plugin| W[PipeWire • codec and jack routing]
    M --> W
    G --> X[Save, release resources, restore policy]
    M --> X
    K --> X
    X -->|resume row and input| F
    S --> B[Fixed controls • lid, charge and performance policy]
    B --> W
    H[Offline signed update or reader repair] --> V
```

| Boundary | Present supplier and decision |
| --- | --- |
| Silicon and firmware | H700 ROM is fixed. Keep board-specific SPL training, TF-A and U-Boot with their source and recovery evidence. C runs one-copy live detection. Firmware and card prefix are outside ordinary app updates. |
| Kernel and board | birdOS controls kernel build, patch selection, early input and service ordering. ROCKNIX contributes Linux configuration, board patches, DT, driver and firmware inputs. Keep module ABI, display, analog, rumble and variable RAM coverage. |
| Early menu | Freestanding birdOS launcher owns framebuffer, direct input and a single pending selection. It works before storage or app readiness. The final supervisor owns provider teardown and recovery. |
| Runtime | Pruned SYSTEM supplies the loader, libc, systemd, D-Bus, udev, Mesa, audio server, interpreters, scripts, assets and compatibility libraries. The [source builds](tools/system/README.md) replace both client library sets and assemble a separate systemd root. QEMU checks services and override precedence. C still runs the reference PID 1. |
| Services | Fixed workers own power keys, brightness, charge cap and volume. ROCKNIX fake suspend parks secondary CPUs. Keep USB maintenance distinct from optional PortMaster Wi-Fi. Bluetooth and HDMI remain unverified options. Do not infer disuse from offline tests. |
| Applications | C dispatches GB and Listen only. The installed packs supply Gambatte and MPV. Full configurations also need other cores, 32-bit libraries, standalone providers, Watch, Read and native ports. Preserve one kiosk path across ports. |
| Persistent state | Retain [STORAGE](docs/STORAGE.md), owner identity, configuration, controller mappings, [save paths and content](docs/DATA_V1.md) independently of replaceable components. Keep migration copy-based. |
| Failure and update | A failed provider must relinquish resources. Ordered shutdown remains with systemd. A failed verified boot stops for external repair. Preserve [signed transitions](docs/OFFLINE_UPDATE.md), selected inventory and recovery copies. No update of the raw prefix. |

See the [C comparison](docs/BOOT_TO_GAME_HANDOFF.md#stage-1-update--isolated-composition)
for shared paths, installation limits and the next verification gate.
