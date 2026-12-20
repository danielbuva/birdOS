# ROCKNIX compatibility

The historical audit recorded why the stock-root system retained a known
working distribution. The installed provider, reference build and isolated
experiments may now differ. Match the manifest before drawing conclusions.

| Question | Starting evidence |
| --- | --- |
| What was accepted? | [Active path](ACTIVE_PATH.md) and past compatibility decisions (`git show b9ba081:docs/history/ROCKNIX_AUDIT.md`) |
| Which files ship together? | [Component sets](docs/COMPONENTS.md), the selected manifest and actual SYSTEM contents |
| What still depends on a vendor build? | [RetroArch recipe](tools/retroarch/README.md), SDK inputs, dynamic dependencies and runtime-loaded plugins |
| What must survive? | [Device contract](DEVICE_PROFILE.md), [persistent data](docs/DATA_V1.md) and [signed updates](docs/OFFLINE_UPDATE.md) |

For each path, identify upstream source, ROCKNIX patches, birdOS policy,
runtime consumers and recovery use. Inspect optional configurations too.
A direct KMS RetroArch session cannot establish what MPV, external display
users or kiosk ports need. Verify clean source builds and compare real
workloads before retiring a dependency. Follow the [dev plan](DEV_PLAN.md).

## Stage 1 ownership map

C/C packs1 is a working development reference. The promoted stock-root
release and the experimental roots are separate builds. Solid arrows
trace the hardware and runtime contracts. Dotted arrows show build inputs,
private compositions and experiments. Full, multilib, native and split are alternatives.
The guest substitutes the physical launcher and hardware workers. Only
the installed reference runs PID 1 on C.

```mermaid
flowchart TD
    ROM[H700 ROM] --> SPL[SPL • live DRAM training and SD]
    SPL --> ATF[Trusted Firmware-A • EL3]
    ATF --> U[U-Boot • selected entry and kernel load]
    U --> L[Linux 7.0.11 • DTB and matched modules]
    HW[RG34XX-SP • Cortex-A53, Mali, panel, codec, PMIC, keys, SDIO and USB] --- L
    Blobs[Realtek firmware and signed radio data] --> L
    L --> E[BusyBox initramfs • bird-early]
    E --> F[Freestanding launcher • framebuffer and direct evdev]
    E --> V[Verify release and mount storage]
    V --> S[Installed pruned ROCKNIX SYSTEM • systemd and udev]
    V --> D[Preserved STORAGE and DATA • settings, content and saves]
    D --> C[Card catalog, favorites and resume position]
    C --> F
    H[Signed offline update or external repair] --> V
    Sources[Pinned upstream sources and board patches] -.-> Boot[SPL, BL31, U-Boot, Linux and early tools]
    Sources -.-> SDK[Buildroot • GCC and glibc for AArch64 and armhf]
    SDK -.-> Base[Source systemd, udev, D-Bus, Mesa, seatd, audio and networking]
    SDK -.-> Apps[Frontends, 35 A64 cores, 3 armhf, MPV and native apps]
    Board[Board profile] -.-> Maps[Generated bindings in both RetroArch binaries]
    Maps -.-> Apps
    Opt[Core locale tables] -.-> Diff[Build-time differences for four cores]
    Diff -.-> Apps
    UI[Private language choices • all or selected with English] -.-> Cat[Prepared KOReader catalogs and PPSSPP INIs]
    Cat -.-> Full[Full or multilib SquashFS]
    Cat -.-> Native[Native SquashFS • no DS or managed ports]
    Apps -.-> Native
    Base -.-> Native
    Native -.-> Lab
    SDK -.-> PortsABI[Isolated port dependencies and four shared libraries]
    PortsABI -.-> Full
    Extras[Standalone providers, Box64 and optional Box86, proprietary imports] -.-> Full
    Base -.-> Full
    Apps -.-> Full
    Pages[Existing configurator IDs] -.-> Split[Packs base plus 35 core packs and shared MPV]
    Apps -.-> Split
    Base -.-> Split
    Split -.-> Lab[Private layout A • signed restart and repair]
    Full -.-> Lab
    Boot -.-> Guest[Private FAT handoff • virtual hardware]
    Lab -.-> Guest
    Seed[Fresh ext4 seed from defaults] -.-> Guest
    Guest -.-> A
    S --> A[Application readiness • profile and services]
    S -->|installed kernel and sockets| Trial[Isolated C trials]
    Apps -.-> Trial
    A --> R[Supervisor and scoped content runner]
    F -->|one cancellable intent| R
    R --> P[Resolve provider and verify detached pack when needed]
    P --> Settings[Game policy • cached settings or ordered generation]
    D --> Settings
    Settings --> G[RetroArch • direct DRM, udev, shared save policy]
    Pad[Compiled H700 or scored override and accessory profiles] -.-> G
    G -->|dynamic Libretro ABI| Core[Selected core • simulation and serialization]
    Core --> G
    P --> M[Listen and Watch • MPV and controls]
    P --> Reader[Read • native KOReader or legacy import]
    P --> Ports[Shared native ports and PortMaster]
    P --> Standalone[PPSSPP, OpenBOR and closed DraStic]
    Reader --> K[bird-kiosk • wlroots fullscreen]
    Ports --> K
    Standalone --> K
    M --> K
    K --> GPU[Mesa Panfrost and KMS • panel or optional HDMI]
    G --> GPU
    G -->|ALSA plugin| W[PipeWire and WirePlumber • codec and jack routing]
    M --> W
    W --> Out[Speaker, headphones, HDMI or Bluetooth]
    Base -.-> Pre[Two verified startup suspend variants plus runtime fallback]
    Pre -.-> B
    S --> B[Controls • lid, charge, volume and CPU policy]
    B --> W
    Base -.-> Network[IWD association, NetworkManager IP, USB maintenance and SSH]
    Base -.-> BlueZ[BlueZ • bonds and optional agent]
    BlueZ -.-> W
    Base -.-> W
    G --> X[Save, release resources and restore policy]
    K --> X
    Standalone --> X
    X -->|resume row and input| F
```

| Boundary | Present supplier and decision |
| --- | --- |
| Silicon and firmware | H700 ROM is fixed. Keep board-specific SPL training, TF-A and U-Boot with their source and recovery evidence. C runs one-copy live detection. Firmware and card prefix are outside ordinary app updates. |
| Kernel and board | birdOS controls kernel build, patch selection, early input and service ordering. ROCKNIX contributes Linux configuration, board patches, DT, driver and firmware inputs. Keep module ABI, display, analog, rumble and variable RAM coverage. |
| Early menu | Freestanding birdOS launcher owns framebuffer, direct input and a single pending selection. It works before storage or app readiness. The final supervisor owns provider teardown and recovery. |
| Runtime | Pruned SYSTEM supplies the loader, libc, systemd, D-Bus, udev, Mesa, audio server, interpreters, scripts, assets and compatibility libraries. The [source builds](tools/system/README.md) replace both client library sets and assemble a separate systemd root. QEMU checks services and override precedence. C still runs the reference PID 1. |
| Services | Fixed workers own power keys, brightness, charge cap and volume. ROCKNIX fake suspend parks secondary CPUs. Keep USB maintenance distinct from optional PortMaster Wi-Fi. Bluetooth and HDMI remain unverified options. Do not infer disuse from offline tests. |
| Applications | C dispatches GB and Listen only. The installed packs supply Gambatte and MPV. Full configurations also need other cores, 32-bit libraries, standalone providers, Watch, Read and native ports. Preserve one kiosk path across ports. The [native profile](tools/system/README.md#native-applications-without-compatibility-imports) retains PPSSPP, OpenBOR and native reading independently of the compatibility imports. |
| UI and content | [Build-time availability](tools/system/README.md#language-resources) serves KOReader and PPSSPP. Keep book fonts, keyboards, game language and per-user choices independent. RetroArch and its cores still ship compiled translations. |
| Persistent state | Retain [STORAGE](docs/STORAGE.md), owner identity, configuration, controller mappings, [save paths and content](docs/DATA_V1.md) independently of replaceable components. Keep migration copy-based. |
| Failure and update | A failed provider must relinquish resources. Ordered shutdown remains with systemd. A failed verified boot stops for external repair. Preserve [signed transitions](docs/OFFLINE_UPDATE.md), selected inventory and recovery copies. No update of the raw prefix. |

See the [C comparison](docs/BOOT_TO_GAME_HANDOFF.md#stage-1-update--isolated-composition)
for shared paths, installation limits and the next verification gate.
