# PCE Fast guarded ordinary RAM (experimental, guest)

Unselected review for #5, light-core optimizer. No production recipe changes.
Do not enable until the hardware owner decides. The two changed source files
preprocess byte-for-byte identically to the originals when the switch is absent.
The core patch is relative to the *prepared* Beetle PCE Fast source.

Pinned 7e9b257b8a591cb7e00f9e55371edba19db9799c, archive
8a82f29a13c53fec049c8aeef2ddccba90830d4a6a341ce8c94772a643bac19f.
Actual `cores_prepare_source` and selected state/pixels/start/vendor transforms.
GCC 14.2 ARM64 rootless, exact A53 flags and revision identity, ordinary
two-pass PGO (89 nonempty gcda files in each build; 600 training rows identical).
QEMU 10.0.13 built from authenticated Debian sources, unchanged model passes
34 control sequences plus function/line attribution. Neither compiler nor QEMU
is evidence of handheld timing or battery draw.

`HuC6280_Run` reads/writes ordinary 8 KiB RAM through function pointers. The
selected form recognizes only the same emulated bank AND exact installed
ordinary RAM handler, with the same index. Reads use the normal F8 handler;
writes include the F8 handler and original F9-FB mirror handler. All other
callbacks, including changed callbacks at F8/F9-FB, still execute normally.
Do not generalize to I/O or arbitrary mapped banks. No changes to timing,
memory layout, interrupts, state, or the default compiled code.

| 600 frames | Base core-only modeled cycles | Candidate | Difference |
| --- | ---: | ---: | ---: |
| Frame.pce | 1,146,260,454 | 1,082,737,220 | -5.54% |
| Scroll.pce | 1,146,186,777 | 1,082,448,175 | -5.56% |

The second program is a visual-only variation of the existing authored
diagnostic, not an independent title. It changes raster position and vertical
scroll only; the original diagnostic sound instructions are unchanged.
Both have 598 distinct picture hashes and 597 frames with nonzero audio.
No ROM or audio is included in this review.

Baseline top five core shares (Frame/Scroll): HuC6280_Run 55.78/55.78%
(interlock 19%, address 12%); VDC_RunFrame 16.10/16.11% (address 5%, port
4%, interlock 3%); DrawBG 5.80/5.80% (interlock 12%, address 7%);
DrawSprites 5.18/5.17% (branch/guess); BaseRAMRead 5.07/5.07%
(address 22%, interlock 11%). The matching ordinary read/write work moves
into the interpreter rather than remaining separate functions. The large
inlined interpreter itself grows in modeled cycles; whole-core cycles fall.

Both variants' 600-frame profile rows match, as do separate 3,000-frame
ordinary play runs (6,000 rows), save after 3,000 frames, 60-frame write
continuations, 600-frame self-load and 600-frame two-way cross-load
continuations for both programs. Raw state bytes equal: Frame SHA-256
fdf88e8f5f697af8902348c1af1a6dffe70a3739980127f33253393898765f92;
Scroll SHA-256 1baa5ba020505e589915c3a2ab27e3f51ec6f996345b763a69f9481b74b079ea.
Unstripped ELF sizes: 1,155,448 → 1,155,424 bytes. Baseline and candidate
SHA-256 fbe37cf624b9ba7cc2f04861aae5e8dad88084eadfd37bff99af28714f392df8
and 922d1ec0b7825d9f4fa556d262e703b0e2ae8ed086d0a248f14109b42852659d.
Off-default preprocessing equality checked in both affected translation
units; patch reverse dry-run has zero fuzz.

## Source-only static comparisons

`ram.c` is an isolated numerical model of the original and candidate
read/write expressions, including callback replacement in an otherwise
ordinary RAM bank and observable non-RAM callback side effects. It is not
the complete interpreter. The fixed seed and mode in `spec.json` define the
inputs. The model includes reference callback activity in the aggregate.
All nine static forms pass one million cases in each of two distributions;
both digests match in all nine. With the unchanged variants.py, the best
form K_READ=1 K_WRITE=2 predicts -15.31% (mostly RAM), -5.53% (mixed).
Actual whole-core results above take precedence over this microbenchmark.

From the repository root, copy this review directory into a fresh scratch
folder or pass its spec directly to the existing tool:

```sh
python3 tools/a53/variants.py search tools/cloud/pce-guarded-ram-review/spec.json \
  --out /tmp/pce-ram-forms --plugin /path/to/cycles.so --qemu /path/to/qemu-aarch64
```

For each generated static program run both `0 1000000` and `1 1000000`.
Expected digest/side effects: `bfef2e83 884193` and `91fa24e6 459339`.
The deterministic numerical inputs are generated in the program. No binary
is committed. For Scroll, copy `tools/a53/frame-roms/pce.s` to scratch,
apply `scroll-visual.patch` there, and assemble with the existing PCE section
of `tools/a53/frame-roms/build.sh`. Input SHA-256 ebcbfb19cde33c0728065a85e75bc4e221472c184b996e4c03f8171f7e1fe695
and 719187ae34c1ca475d1f79ac26bd77ddded9db31d8435b9c278b00bc167d3e56.
Apply `pce-guarded-ram-review.patch` after ordinary source preparation and
use `-DBIRD_PCE_DIRECT_BASE_RAM` in C/C++ flags only for the candidate.

Needs owner review: independent held-out workloads including mapper/cheat
use, CD/arcade card, device frame/audio precision, save/recovery and
fast-forward/energy on the handheld. The derived visual variation does
not meet the independent-program criterion; therefore do not merge or
enable without the owner accepting or replacing that evidence.
