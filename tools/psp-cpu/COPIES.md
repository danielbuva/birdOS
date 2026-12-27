# Calls into libc from the emulation thread

The [handheld profile](PROFILE.md) attributes 9.5% of the emulation
thread in one scene to an unidentified location in libc. Only a symbol
or caller trace on the same build can confirm the function and its users.
These separate homebrew runs show which calls to investigate.

The table sums byte counts from direct calls to `memcpy` and `memmove`
in the GLES [control](README.md). The last two columns describe the
largest caller **by total bytes** on pictures 2–16. The row for plain
samples includes the SAS copies. No audio code was changed.

| Load | Bytes on 1 | Bytes on 2–16 | Largest caller on 2–16 | Its bytes / calls |
|---|---:|---:|---|---:|
| integer | 801,863 | 292,343 | DrawEngineGLES::Flush | 99,488 / 254 |
| vector | 817,530 | 291,552 | DrawEngineGLES::Flush | 99,488 / 254 |
| skin | 1,647,721 | 8,469,186 | DrawEngineGLES::Flush | 6,600,960 / 120 |
| draws | 1,222,129 | 7,287,561 | DrawEngineGLES::ApplyDrawState | 4,445,056 / 89 |
| textures | 1,341,825 | 70,515,187 | TexCacheMap::AddRange | 66,146,928 / 3,805 |
| sas | 848,399 | 1,015,735 | SasVoice::ReadSamples | 709,280 / 885 |
| calls | 2,693,281 | 291,161 | DrawEngineGLES::Flush | 99,488 / 254 |
| geometry | 1,062,444 | 2,455,461 | DrawEngineGLES::Flush | 1,958,986 / 809 |
| vag | 806,079 | 306,519 | DrawEngineGLES::Flush | 99,488 / 254 |
| atrac | 838,726 | 675,444 | ff_atrac_gain_compensation | 122,880 / 120 |

* On the first picture of **calls**, `IRNativeRegCacheBase::Start`
  copied 2,014,208 bytes. It copies 512 and 3,072 bytes for each of
  the 562 block compilations. Three more blocks compile on picture 2.
* On **textures**, `TexCacheMap::AddRange` moved 249,440 bytes on
  picture 1. Inserting each new palette variant into a sorted array
  can shift the same entries repeatedly. Its largest single move on
  pictures 2–16 was 63,648 bytes. The [range index checks](RANGES.md)
  test the tradeoff between insertion, lookup and removal.

## Batching palette uploads

Repeating the textures trace on the detailed `--work` control gave the
same byte totals and `AddRange` counts. With [`--batch`](patches/batch.patch)
the total counts include range merging, sorting and vector growth.

| Pictures | All direct copy bytes off | All direct copy bytes on | MergeRanges bytes / calls | Largest merge move |
|---|---:|---:|---:|---:|
| 1 | 1,341,825 | 1,098,737 | 192 / 4 | 48 |
| 2–16 | 70,515,187 | 5,461,459 | 1,005,840 / 3,810 | 496 |

The largest caller by bytes across 2–16 with batching was
`TextureCacheGLES::BindTexture` (2,483,712 bytes in 84 calls, unchanged).
The number of range moves stayed high, but each moved a shorter suffix.
These results apply to the indexed grid. They do not identify the
handheld libc symbol.

## Coverage

[copy_report.py](copy_report.py) verifies the unstripped executable, ELF
and settings against the captured control. The [plugin](profile/copies.c)
uses the executable's entry point to relocate the two PLT addresses.
It recognizes direct A64 B and BL instructions to those stubs, including
tail calls, and reads the byte count from X2. It records aggregate counts
per call site and picture on the thread that swaps. `addr2line` names
the containing symbol, which can include inlined functions.

There are no capture readbacks in this pass. It excludes the renderer,
indirect calls, inline copies and calls made within shared libraries.
Volumes can vary with queue growth and allocation. They measure neither
time nor memory bus traffic. Use the uninstrumented timing pass for
mean and slowest host pictures.
