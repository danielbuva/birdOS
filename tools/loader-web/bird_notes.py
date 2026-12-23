# SPDX-License-Identifier: GPL-2.0-or-later
"""Interpret linked bird-boot sites and keep review judgments separate."""

import struct
from collections import Counter

from roles import role

PREFIX = "bird-boot:"
ROLES = {
    "_start": "Masks exceptions, sets up translation, samples the control tree and clears uninitialized data.",
    "vectors": "Routes each exception vector to the fault handler.",
    "fault": "Arms a short watchdog restart after an exception.",
    "leave": "Disables translation and caches, cleans cache lines and branches with the entry registers.",
    "cpu_to_fdt64": "Converts a 64-bit value to device tree byte order.",
    "load": "Finds the selected boot files and starts the panel and streaming decoder.",
    "behind": "Checks the CPU clock and lets the decoder work while archive bytes remain.",
    "arriving": "Checks the CPU clock and passes completed ranges to the decoder while more bytes are due.",
    "go": "Copies the final assembly routine and calls the copy outside the payload.",
    "uboot": "Reads the fallback image, checks its checksum and enters it or signals failure.",
    "boot": "Guards recovery, checks memory and image placement, edits the Linux tree and hands off.",
    "spl_report": "Copies six ordered first-stage counter marks when the completion word is valid.",
    "card_open": "Starts the shared deadline for the card reader.",
    "card_read": "Reads sectors using the controller’s descriptor chain and reports completed pieces.",
    "card_read_slowly": "Reads the recovery payload through the card controller’s data register.",
    "part": "Adds the preceding file extents to a read-progress callback.",
    "sector": "Finds the requested sector in the metadata cache or refills one slot.",
    "following": "Looks up the next cluster in the file allocation table.",
    "look": "Matches a path component against directory names and entry types.",
    "files_open": "Checks the partition and FAT32 header and locates the first data cluster.",
    "file_find": "Walks the path and bounds the file’s cluster chain and extents.",
    "file_read": "Reads successive file extents and forwards progress to the selected consumer.",
    "word@choice.c": "Matches one selector directive followed by a space.",
    "take": "Validates and copies a selector value into a bounded field.",
    "choice_parse": "Accepts a single boot selection and its kernel, tree, archive and arguments.",
    "unpack_kind": "Recognizes plain Zstandard or the marked branch-filtered kernel format.",
    "place": "Restores relative call and page addressing for a marked kernel.",
    "unpack_begin": "Starts the Zstandard decoder in a fixed workspace.",
    "unpack": "Decodes complete input chunks into the Linux image while the read budget permits.",
    "unpack_behind": "Continues decoding the staged kernel during an archive read.",
    "unpack_end": "Finishes decoding and reports the verified image length or failure.",
    "twi": "Requests a two-wire bus operation and checks completion and status.",
    "pmic_read": "Reads back the processor supply setting from the power chip.",
    "cpu_voltage": "Checks the existing supply, requests the higher setting and checks readback.",
    "cpu_clock": "Selects the faster processor clock after the voltage ramp and loop lock.",
    "cpu_report": "Writes voltage, loop state and counter marks to the Linux tree.",
    "word@bird-panel.c": "Clocks one command or data word onto the panel bus.",
    "command": "Holds panel chip select across a command and its data.",
    "left": "Returns the remaining reset, startup or wake guard interval.",
    "bird_panel_file": "Checks a linked panel command list and extracts its delays.",
    "bird_panel_step": "Advances the panel sequence when ready and reads the power mode.",
    "bird_panel_finish": "Waits out any remaining wake guard and checks panel status.",
    "bird_panel_which": "Requires one supported panel in the Linux tree and identifies its revision.",
    "bird_panel_mark": "Marks the panel supply on before reporting the panel awake.",
    "now_ns": "Converts a counter sample to nanoseconds for panel deadlines.",
    "wait_ns": "Polls the counter for a requested panel bus interval.",
    "out": "Drives a panel pin at the requested logic level.",
    "in": "Releases a panel pin for input.",
    "get": "Samples one panel input bit.",
    "bird_panel_poll": "Checks for a pending panel step alongside other boot work.",
    "bird_panel_start": "Selects the panel commands and starts the reset sequence.",
    "bird_panel_fdt": "Finishes a pending wake and records panel status in the Linux tree.",
    "HUF_fillDTableX2ForWeight": "Fills the two-symbol Huffman decoding table for one weight.",
    "BIT_initDStream": "Initializes a bounded bit reader from the end marker.",
    "HUF_selectDecoder": "Chooses between Huffman decoding strategies from the block sizes.",
    "HUF_readStats_body_default": "Reads Huffman symbol weights and checks the resulting table.",
    "HUF_readStats_wksp": "Reads Huffman symbol weights using a supplied workspace.",
    "ZSTD_freeDDict": "Releases a prepared decoding dictionary.",
    "ZSTD_getDictID_fromDDict": "Reads the identifier of a prepared decoding dictionary.",
    "ZSTD_frameHeaderSize_internal": "Computes the encoded frame header length.",
    "ZSTD_DCtx_selectFrameDDict": "Looks up the frame’s prepared dictionary in the decoder.",
    "ZSTD_initStaticDCtx": "Builds the decoding context in caller-owned memory.",
    "ZSTD_getFrameHeader_advanced": "Parses the frame format and checks its header fields.",
    "ZSTD_decodeFrameHeader": "Applies the frame parameters to the decoding context.",
    "ZSTD_nextSrcSizeToDecompress": "Returns the exact input length needed by the next decoding step.",
    "ZSTD_decompressContinue": "Consumes the next frame segment and advances the decoder state.",
    "ZSTD_decompressBegin": "Resets the decoder to start a new frame.",
    "ZSTD_getDictID_fromDict": "Reads a dictionary identifier from its encoded header.",
    "ZSTD_safecopy": "Copies a sequence while respecting its output boundary.",
    "ZSTD_safecopyDstBeforeSrc": "Copies a bounded sequence with destination preceding source.",
    "ZSTD_execSequenceEndSplitLitBuffer": "Emits a final sequence when literals occupy split buffers.",
    "ZSTD_execSequenceEnd": "Emits a sequence near the end of the output buffer.",
    "ZSTD_buildFSETable_body_default": "Builds a finite state entropy table from normalized counts.",
    "ZSTD_buildSeqTable": "Selects or builds the entropy table for a sequence component.",
    "ZSTD_initFseState": "Initializes one entropy decoder state from input bits.",
    "ZSTD_decompressSequencesLong_default": "Expands sequences using the long-distance decoding loop.",
    "ZSTD_getcBlockSize": "Decodes a block header and returns the encoded size.",
    "ZSTD_decodeLiteralsBlock": "Decodes a block’s literal bytes.",
    "ZSTD_decodeSeqHeaders": "Parses sequence counts and their entropy table descriptions.",
    "ZSTD_decompressBlock_internal": "Reconstructs one compressed block from literals and matched sequences.",
    "ZSTD_checkContinuity": "Updates decoder history when the output address changes.",
    "ZSTD_isError": "Checks whether the decoder returned an error code.",
    "ZSTD_customFree": "Dispatches a configured allocator’s release operation.",
    "FSE_buildDTable_internal": "Constructs a finite state entropy decoding table.",
    "xxh64": "Computes a 64-bit checksum in one pass.",
    "xxh64_reset": "Initializes the streaming checksum state.",
    "xxh64_update": "Accumulates decoded bytes into the frame checksum.",
    "xxh64_digest": "Finalizes the frame checksum for comparison.",
    "fdt_ro_probe_": "Checks the tree header for read access.",
}
TRIGGERS = {
    "vectors": "An exception vectors through VBAR_EL2.",
    "place": "A marked branch-filtered kernel selects separate output and placement.",
    "fault": "Any exception taken through those vectors.",
    "uboot": "Unfinished start, failed count readback or unsupported memory, selector, tree, image or layout.",
    "card_read_slowly": "Recovery is selected and needs the fallback sectors.",
    "strcmp": "The selector has DEFAULT, PROMPT or TIMEOUT.",
    "strrchr": "A legacy tree encodes a full path as the node name.",
    "bird_panel_finish": "Tree handoff begins while the panel is still in its wake interval.",
    "HUF_decompress1X2_usingDTable_internal": "The literal block uses the single-stream two-symbol Huffman decoder.",
    "ZSTD_safecopy": "Sequence output reaches a bounded copy path.",
    "ZSTD_safecopyDstBeforeSrc": "The bounded copy has its destination before its source.",
    "ZSTD_execSequenceEndSplitLitBuffer": "The end of a sequence needs the split-literals path.",
    "ZSTD_execSequenceEnd": "The sequence is close enough to the buffer boundary to need checked output.",
    "ZSTD_decompressSequencesLong_default": "The decoder selects its long-distance sequence path.",
    "ZSTD_customFree": "A dictionary release reaches a custom deallocator. No such configuration observed.",
    "xxh64": "The prepared dictionary table uses the one-shot hash. No dictionary configured here.",
}
for name in (
    "ZSTD_freeDDict",
    "ZSTD_getDictID_fromDDict",
    "ZSTD_DCtx_selectFrameDDict",
    "ZSTD_getDictID_fromDict",
):
    TRIGGERS[name] = (
        "Linked dictionary handling path. Whether the fixed decoder configuration can take it is unknown."
    )


def symbol(fn):
    raw = fn.split(":", 1)[-1]
    return raw if raw.startswith("word@") else raw.split("@")[0].split(".")[0]


def describe(fn, text, status):
    if status == "boundary":
        return (
            "Returns from secure firmware into the non-secure image."
            if fn == text.root
            else "Marks the unexecuted first Linux instruction.",
            "needed",
            "Trace boundary.",
        )
    name = symbol(fn)
    purpose = role(name, ROLES)
    if name.startswith("HUF_decompress"):
        purpose = "Decodes " + (
            "four interleaved Huffman streams."
            if "4X" in name
            else "one Huffman stream."
        )
    if name.startswith("HUF_readDTable"):
        purpose = "Reads the symbol weights and builds a Huffman decoding table."
    if name.startswith("FSE_readNCount"):
        purpose = "Reads normalized finite state entropy symbol counts from a compressed header."
    if name.startswith("FSE_decompress"):
        purpose = "Expands finite state entropy data using a caller-supplied workspace."
    if name in ("uboot", "card_read_slowly", "fault", "vectors"):
        return (
            purpose,
            "needed",
            "Preserve fault handling and the existing recovery route.",
        )
    if name in (
        "bird_panel_mark",
        "bird_panel_fdt",
        "fdt_path_offset",
        "fdt_node_offset_by_compatible",
    ):
        return (
            purpose,
            "question",
            "Investigate repeated lookups while preserving all checks and properties.",
        )
    if name in (
        "ZSTD_freeDDict",
        "ZSTD_getDictID_fromDDict",
        "ZSTD_DCtx_selectFrameDDict",
        "ZSTD_getDictID_fromDict",
        "ZSTD_customFree",
        "xxh64",
    ):
        return (
            purpose,
            "question",
            "Prove dictionary configuration constraints before any size-only removal.",
        )
    if name in ("wait_ns", "word@bird-panel.c", "bird_panel_step", "bird_panel_finish"):
        return (
            purpose,
            "needed",
            "Preserve bus timing and the awake check for both panel revisions.",
        )
    if name.startswith(("ZSTD_", "HUF_", "BIT_", "FSE_", "xxh")):
        return (
            purpose,
            "needed",
            "Retain bounded decoding and checksum support across valid block forms.",
        )
    if name in (
        "load",
        "card_read",
        "file_read",
        "file_find",
        "following",
        "look",
        "files_open",
        "sector",
        "part",
        "card_open",
    ):
        return (
            purpose,
            "needed",
            "Retain checked file reads, progress limits and fragmented-file handling.",
        )
    if name in ("cpu_clock", "cpu_voltage", "twi", "pmic_read"):
        return (
            purpose,
            "needed",
            "Clock selection must respect the supply and lock checks.",
        )
    if name.startswith("fdt_"):
        return purpose, "needed", "Preserve checked tree access and the Linux handoff."
    if status != "ran":
        return (
            purpose,
            "question",
            "An alternate input or recovery condition may still need this.",
        )
    return (
        purpose,
        "needed",
        "Supports this boot path. No independent removal established.",
    )


def sites(text, caller, callee):
    return sorted(
        pc
        for pc, (dst, typ) in text.direct.items()
        if text.owner[pc] == PREFIX + caller and text.owner.get(dst) == PREFIX + callee
    )


def configure(text, binary):
    text.triggers = {
        name: TRIGGERS[symbol(name)] for name in text.start if symbol(name) in TRIGGERS
    }
    text.panel_guards = {}
    for model in ("original", "revised"):
        at = text.sym["bird_panel_" + model] - text.base
        assert binary[at : at + 16] == b"PANEL-FIRMWARE\0\1"
        text.panel_guards[model] = struct.unpack_from(">HH", binary, at + 32)
    assert text.panel_guards == {"original": (1, 10), "revised": (10, 50)}
    fallbacks = sites(text, "boot", "uboot")
    assert len(fallbacks) == 3
    reasons = dict(
        zip(
            fallbacks,
            (
                "The unfinished-start word failed its write/readback check.",
                "A prior start left a nonzero count with the expected tag.",
                "Unsupported memory, input files or failed image/tree checks allow U-Boot to try.",
            ),
            strict=True,
        )
    )

    def condition(k, ran):
        caller, site, kind, callee, _ = k
        if kind == "entry":
            return "BL31 exception return to EL2h with the experimental payload in RAM."
        if kind == "handoff":
            return "Copied leave code branches to the decoded Linux Image in x20."
        if kind == "return":
            return None
        pc = int(site, 16)
        if pc in reasons:
            return reasons[pc]
        if caller == PREFIX + "load" and callee == PREFIX + "card_read":
            return (
                "Read one kernel sector to decide the format before touching the panel."
            )
        if caller == PREFIX + "uboot" and callee == PREFIX + "go":
            return "Fallback read succeeded and the payload checksum matches."
        if caller == PREFIX + "boot" and callee == PREFIX + "go":
            return "Image placement and Linux tree succeeded. Clear the unfinished-start count."
        if caller == PREFIX + "go" and callee == PREFIX + "leave":
            return "Observed branch to the assembly copy after cache maintenance."
        if callee == PREFIX + "bird_panel_poll":
            return {
                "load": "Panel work can begin after format recognition.",
                "bird_panel_start": "Start the selected panel sequence.",
                "card_read": "Card transfer is not yet complete.",
                "unpack": "Decoder made progress on a complete segment.",
            }.get(symbol(caller))
        if callee == PREFIX + "bird_panel_mark":
            return "The panel power-mode read returned the awake bit."
        if callee == PREFIX + "unpack" and caller == PREFIX + "arriving":
            return (
                "Kernel read progress reports a completed range and more bytes are due."
            )
        if callee == PREFIX + "unpack_behind":
            return "The archive read callback reports more bytes due."
        if callee == PREFIX + "unpack" and caller == PREFIX + "unpack_end":
            return (
                "All reads finished. Decode any remaining input with no overlap budget."
            )
        if caller == PREFIX + "vectors" and callee == PREFIX + "fault":
            return f"An EL2 exception selects vector slot {(pc - text.sym['vectors']) // 128}."
        if caller == PREFIX + "uboot" and callee in (
            PREFIX + "card_open",
            PREFIX + "card_read_slowly",
        ):
            return "Recovery was selected. Start a fresh card deadline and read the fallback sectors."
        if caller == PREFIX + "place" and callee == PREFIX + "memcpy":
            return (
                "The marked kernel finished decoding. Copy any remaining partial word."
            )
        if caller == PREFIX + "choice_parse" and callee == PREFIX + "strcmp":
            return (
                "A DEFAULT label must match the selected label."
                if pc == 0x4A0030C4
                else "A PROMPT or TIMEOUT argument must be zero."
            )
        if (
            caller == PREFIX + "bird_panel_start"
            and callee == PREFIX + "bird_panel_file"
        ):
            return (
                "Use the revised panel command list."
                if pc == 0x4A0047E4
                else "Use the original panel command list."
            )
        if callee == PREFIX + "bird_panel_finish":
            return (
                "Panel stats exist and the state is BIRD_PANEL_WOKEN at tree handoff."
            )
        if caller == PREFIX + "fdt_get_name" and callee == PREFIX + "strrchr":
            return "A legacy tree contains full path names."
        if (
            caller == PREFIX + "fdt_path_offset_namelen"
            and not ran
            and callee
            in {
                PREFIX + "memchr",
                PREFIX + "strlen",
                PREFIX + "fdt_path_offset_namelen",
            }
        ):
            return "The path is relative. Resolve its first component through /aliases."
        if caller == PREFIX + "fdt_open_into" and callee == PREFIX + "fdt_next_tag":
            return "A version 16 tree needs a walk to determine its structure size."
        if not ran and kind in ("call", "tail"):
            # The enclosing branch gives a necessary condition. Do not
            # predict the exact compressed input or an indirect destination.
            if symbol(caller) in TRIGGERS:
                return TRIGGERS[symbol(caller)] + " Exact site predicate unknown."
            if symbol(callee) in TRIGGERS:
                return TRIGGERS[symbol(callee)]
        if kind.startswith("indirect") and ran:
            return "Observed register target during " + text.scenario + "."
        return None

    text.condition = condition


def state(s, t, calls):
    import handoff
    from bird import REVISION
    from stage import cache

    text = t.text
    start = PREFIX + "_start"
    yield from handoff.state(s, True)

    def link(kind, item, writer, reader, site, n, detail, evidence="recorded", wait=""):
        return [
            kind,
            item,
            writer,
            reader,
            hex(site) if isinstance(site, int) else site,
            n,
            wait,
            evidence,
            detail,
        ]

    yield link(
        "binary", "source revision", start, start, text.base, 1, REVISION, "static"
    )
    yield link(
        "cache",
        "EL2 entry",
        "bl31:el3_exit",
        start,
        text.base,
        1,
        cache("sctlr_el2", s.model["entry_sys"]["sctlr_el2"]),
    )
    for v, pc, name, value in s.control:
        if name in ("daifset", "vbar_el2", "ttbr0_el2", "mair_el2", "tcr_el2"):
            yield link(
                "register",
                name,
                text.owner[pc],
                "hardware:processor",
                pc,
                1,
                f"Write {value:#x} at visit {v}.",
            )
    for v, pc, op, a, size, value in s.model["probes"]:
        item = (
            "control tree signature" if a == s.model["tree"] else "memory alias check"
        )
        yield link(
            "register",
            item,
            text.owner[pc],
            "hardware:memory",
            pc,
            1,
            f"{op} {size} bytes at {a:#x}, value {value:#x}, visit {v}.",
        )
    yield link(
        "unread",
        "control tree contents after BL31",
        "bl31:el3_exit",
        "unknown",
        s.model["tree"] + 8,
        0,
        "The entry code saves the signature, then clears overlapping BSS. Linux receives the separate file. Later consumers unknown.",
        "static",
    )
    yield link(
        "register",
        "power chip bus address",
        "bl31:el3_exit",
        PREFIX + "cpu_voltage",
        "0x34",
        1,
        "Resident BL31 selected AXP717 at 0x34 from the small tree. EL2 addresses the same chip directly.",
    )
    for visit, op, addr, value in s.chip:
        yield link(
            "register",
            "processor supply " + op,
            PREFIX + "cpu_voltage",
            "hardware:AXP717",
            addr,
            1,
            f"Power chip address 0x34, register {addr:#x}, value {value}, visit {visit}.",
        )
    yield link(
        "repeat",
        "two-wire controller setup",
        PREFIX + "cpu_voltage",
        "hardware:power-bus",
        0x7081414,
        1,
        "Power bus gate and clock are programmed again after SPL and BL31. Power chip readback still gates the clock transition.",
    )
    yield link(
        "repeat",
        "processor clock selection",
        PREFIX + "cpu_clock",
        "hardware:processor",
        0x3001500,
        1,
        "SPL selected a processor clock. EL2 selects the crystal then the new loop after supply readback and lock.",
    )
    alias, source, n = text.copy
    assert len(s.pieces) == sum(
        (count * 512 + 65535) // 65536 for _, _, _, count in s.requests
    )
    for i, (visit, to, lba, count) in enumerate(s.requests, 1):
        yield link(
            "read",
            f"{i:02d} " + s.volume.describe(lba, count),
            PREFIX + "card_read",
            "hardware:card",
            to,
            1,
            f"Sector {lba}, {count} sectors, {count * 512} bytes to {to:#x}. Command at visit {visit}.",
        )
    yield link(
        "register",
        "inherited card",
        "bl31:el3_exit",
        PREFIX + "card_read",
        0x402000C,
        1,
        "SPL left four-bit width and clock enabled. EL2 did not identify the card again.",
    )
    first = s.volume.locations["KERNEL"][0]
    visits = [count for _, _, sector, count in s.requests if sector == first]
    assert len(visits) == 2 and visits[0] == 1 and visits[1] > 1
    yield link(
        "repeat",
        "kernel first sector",
        PREFIX + "load",
        PREFIX + "file_read",
        sites(text, "load", "card_read")[0],
        2,
        f"Sector {first} read once for the format, then again in the {visits[1]}-sector read. 512 duplicated bytes.",
    )
    yield link(
        "copy",
        "executable exit routine",
        PREFIX + "go",
        PREFIX + "leave",
        alias,
        1,
        f"{n} bytes at {source:#x} copied to {alias:#x} and compared byte for byte before publication.",
    )
    cache_ops = Counter()
    for pc, count in t.hits.items():
        op, args = text.ins[pc]
        if op in ("dc", "ic", "tlbi"):
            cache_ops[text.owner[pc], op, args, pc] += count
    for (owner, op, args, pc), count in cache_ops.items():
        if source <= pc < source + n:
            pc = alias + pc - source
        yield link(
            "cache",
            op + " " + args,
            owner,
            "hardware:processor",
            pc,
            count,
            "Maintenance instruction executed. Physical cache result unknown.",
        )
    for i, (visit, dst, src, amount) in enumerate(s.moves, 1):
        yield link(
            "copy",
            f"move {i:02d}",
            PREFIX + "memmove",
            "hardware:memory",
            dst,
            1,
            f"Visit {visit}, {amount} bytes requested from {src:#x} to {dst:#x}."
            + (" Same address." if dst == src else ""),
        )
    for caller, target, item, detail in (
        (
            "bird_panel_mark",
            "fdt_node_offset_by_compatible",
            "panel lookup",
            "The supply edit may change node offsets. The second lookup locates the panel again.",
        ),
        (
            "boot",
            "fdt_path_offset",
            "chosen node lookup",
            "The panel report also looks up /chosen after node edits.",
        ),
    ):
        pos = sites(text, caller, target)[-1]
        yield link(
            "repeat", item, PREFIX + caller, PREFIX + target, pos, t.hits[pos], detail
        )
    for site, (_, delay, what) in text.intervals.items():
        if not t.hits[site]:
            yield link(
                "delay",
                what,
                text.owner[site],
                "hardware:counter",
                site,
                0,
                "Retry interval per failed poll.",
                "static",
                delay,
            )
    yield from waits(t)


def waits(t):
    """Poll trips are observations. Deadlines and per-try requests are bounds."""
    text = t.text

    def row(kind, fn, offset, op, what, item, detail, deadline="", static=False):
        site = text.sym[fn] + offset
        assert text.ins[site][0] == op and text.owner[site] == PREFIX + fn, (
            fn,
            hex(site),
            text.ins.get(site),
        )
        count = t.hits[site]
        return [
            kind,
            item,
            PREFIX + fn,
            "hardware:" + what,
            hex(site),
            0 if static else count,
            deadline,
            "static" if static or not count else "recorded",
            detail,
        ]

    for fn, offset, item, desc, delay in (
        (
            "card_read",
            0x228,
            "card interrupt status",
            "Command done and data done or auto-stop. No fixed delay.",
            "",
        ),
        (
            "card_read",
            0x264,
            "descriptor ownership",
            "Until the controller clears the owner bit. Each completed piece renews the stall budget.",
            "",
        ),
        (
            "card_read",
            0x3F8,
            "DMA reset",
            "Controller reset bit must clear. Bounded by the card deadlines.",
            "",
        ),
        (
            "card_read_slowly",
            0xC0,
            "fallback FIFO",
            "Wait for queued data or read errors. Uses the same card deadlines.",
            "",
        ),
        (
            "card_read_slowly",
            0x168,
            "fallback read completion",
            "Wait for end-of-data or auto-stop, subject to error and budget checks.",
            "",
        ),
        (
            "twi",
            0x20,
            "two-wire controller",
            "Completion bit for start, address or byte. At most 500 retries with 1 us requests.",
            1,
        ),
        (
            "pmic_read.constprop.0",
            0x40,
            "two-wire read stop",
            "Wait for idle status 0xf8, at most 100 retries with 1 us requests.",
            1,
        ),
        (
            "cpu_voltage",
            0xE8,
            "two-wire write stop",
            "Wait for idle status 0xf8, at most 100 retries with 1 us requests.",
            1,
        ),
        (
            "cpu_clock",
            0xD8,
            "processor clock lock",
            "Bit 28, at most 5,000 retries with 1 us requests. The model locks immediately.",
            1,
        ),
    ):
        device = (
            "card"
            if fn.startswith("card_read")
            else "processor"
            if fn == "cpu_clock"
            else "power-bus"
        )
        yield row("poll", fn, offset, "ldr", device, item, desc, delay)
    yield row(
        "poll",
        "wait_ns",
        0x34,
        "mrs",
        "counter",
        "panel bit timing",
        "Counter tests for the 160 ns and 500 ns requests recorded at the calling sites. No additional fixed delay.",
    )
    for compare, delay, what in text.intervals.values():
        pc = compare - 8
        assert text.ins[pc][0] == "mrs"
        yield [
            "poll",
            what + " counter",
            text.owner[pc],
            "hardware:counter",
            hex(pc),
            t.hits[pc],
            delay,
            "recorded" if t.hits[pc] else "static",
            "Counter tests for the inline request. No additional delay.",
        ]
    for name in ("card_read", "card_read_slowly"):
        for what, delay in (
            ("card stall after last progress", 1500000),
            ("card budget from card_open", 8000000),
        ):
            yield row(
                "policy",
                name,
                0,
                "mov" if name == "card_read" else "cmp",
                "card",
                what,
                "Timeout in us, shared by card polls. No fixed request.",
                delay,
                True,
            )
    yield row(
        "policy",
        "cpu_clock",
        0x14,
        "mrs",
        "power-bus",
        "processor supply ramp",
        "Minimum age since readback before switching clock. Returns early if needed, overlaps other work.",
        700,
    )
    for offset, op, item, delay in (
        (0x48, "ldr", "panel reset", 1000),
        (0x80, "ldr", "panel startup", 10000),
        (0x74, "mov", "panel wake", 5000),
    ):
        yield row(
            "policy",
            "left",
            offset,
            op,
            "panel",
            item,
            "Deadline tests, overlapping file reads. The count is tests of this guard, not full intervals waited.",
            delay,
        )
    for item, delay in zip(("reset", "startup"), text.panel_guards["revised"]):
        addr = text.sym["bird_panel_revised"] + (32 if item == "reset" else 34)
        yield [
            "policy",
            "revised panel " + item,
            PREFIX + "left",
            "hardware:panel",
            hex(addr),
            0,
            delay * 1000,
            "static",
            "Alternative linked command list in milliseconds, unused with this device tree.",
        ]
    yield [
        "policy",
        "remaining panel wake guard",
        PREFIX + "bird_panel_finish",
        "hardware:panel",
        hex(text.sym["bird_panel_finish"]),
        0,
        5000,
        "static",
        "Only the remaining portion of the 5,000 us guard if the panel is still waking. Indirect target unknown.",
    ]
    for name, addr, item, delay in (
        ("boot", 0x30090B8, "normal watchdog, stays armed through entry", 16000000),
        ("boot", 0x30090B8, "broken transfer or missing control tree, restart", 500000),
        ("fault", 0x30090B8, "exception, restart", 500000),
        ("uboot", 0x30090B8, "failed fallback, restart before retry limit", 500000),
        ("uboot", 0x300B130, "fault light toggle after retry limit", 250000),
    ):
        yield [
            "policy",
            item,
            PREFIX + name,
            "hardware:light" if addr == 0x300B130 else "hardware:watchdog",
            hex(addr),
            1 if delay == 16000000 else 0,
            delay,
            "recorded" if delay == 16000000 else "static",
            "Configured interval, no fixed delay charged to the successful run.",
        ]


def decode_scopes(trace):
    """Attribute each streaming request to its active caller, including tails."""
    phases = ("arriving", "behind", "unpack_end")
    counts = Counter()
    visits = Counter()
    names = {PREFIX + k: k for k in phases}
    stack = []
    decoder = PREFIX + "ZSTD_decompressContinue"
    for edge, depth, _, cost, _, _ in trace.events:
        if edge[2] == "return":
            continue
        name = edge[3]
        stack[depth - 1 :] = [name]
        if name == decoder:
            matches = [names[n] for n in stack if n in names]
            if len(matches) != 1:
                raise ValueError(f"unclassified decoder path {stack}")
            phase = matches[0]
            counts[phase] += 1
            visits[phase] += cost
    assert sum(counts.values()) == trace.called[decoder]
    assert sum(visits.values()) == trace.inclusive[decoder]
    return counts, visits


def summary(s, t, hashes, raw, rows, calls, order):
    from bird import BINARY, REVISION
    from stage import provenance, totals

    entry = PREFIX + "_start"
    command = "python3 tools/loader-web/build.py PACKAGE --stage bird-boot --boot-folder BOOT --uboot-archive UBOOT_TGZ"
    count, decoded = decode_scopes(t)
    assert (count["arriving"], count["behind"], count["unpack_end"]) == (397, 66, 0)
    unpack = t.inclusive[PREFIX + "unpack"]
    other = s.tape.count - unpack - t.own[PREFIX + "card_read"]
    assert s.model["secure"] == 177254 and s.model["spl"] == 110833
    assert t.hits[0x4A001958] == t.hits[0x4A004408] == 1
    assert s.tape.count == 236835945 and len(t.events) == 606613
    assert (
        t.inclusive[PREFIX + "unpack"] == 226647662
        and t.own[PREFIX + "card_read"] == 882434
    )
    assert sum(n for _, a, b, n in s.moves if a == b) == 99933
    assert len([r for r in rows if r[3] == "can run"]) == 20
    out = [
        f"# {entry} · bird-boot experiment · {BINARY[:8]}",
        "",
        f"- {entry} · [main at {REVISION[:8]}](https://github.com/danielbuva/birdOS/tree/{REVISION}/kernel/bird-boot) · 78,600 bytes. SHA-256 `{BINARY}`.",
        "- bl31:el3_exit → bird-boot:_start · Standalone replacement in simulated RAM. [Loader 2](../3b970cbb/SUMMARY.md) still goes to [U-Boot proper](../3b970cbb/proper/SUMMARY.md). No card, hardware or Linux code ran.",
        "- spl:jump_to_image → bl31:entry · Both EL2 runs start from verified 3b970cbb with a 2 GiB memory model. SPL visits 110,833 instructions, 12 fewer than the published 4 GiB fixture. The six SPL samples are order tokens.",
        "- bl31:entry → bl31:el3_exit · Only in the experiment, substitute bird-boot and its own 336-byte tree after SPL. BL31 takes 177,254 instructions versus 5,393,808 with the packaged tree. The published BL31 call map uses the packaged tree.",
        "- bl31:sunxi_pmic_setup → bl31:el3_exit · The small tree still selects AXP717 at 0x34. BL31 adds /reserved-memory/tf-a@40000000 and packs 482 bytes at 0x4a013308. Physical power-off with this tree is unknown.",
        "",
        "## bird-boot:_start · counts and first visits in order",
        "",
    ]
    for line in totals(s, t, rows, calls, order):
        if line.startswith("##"):
            break
        out.append(line)
    out.extend(
        [
            "- bird-boot:go → bird-boot:leave → linux:entry · A 256-byte copy runs at 0x4bff0000. The last instruction is br x20 at 0x4bff00f4. Stop before 0x40200000.",
            "- bird-boot:_start → bird-boot:leave · Both caches and translation off at entry, on at 0x4a000074 and off at 0x4bff0024. Maintenance includes 8,704 clean/invalidate operations by set and way in the copy. Cache timing unknown.",
            "",
            "## bird-boot:load · likely time drivers and overlap",
            "",
            f"- bird-boot:card_read · {len(s.requests)} reads, {len(s.pieces)} descriptors. Its {t.inclusive[PREFIX + 'card_read']:,} inclusive instructions include decoding. The card model closes one descriptor per four interrupt polls. The 464 interrupt, 566 ownership and 14 reset tests do not predict device latency.",
            f"- bird-boot:unpack → bird-boot:ZSTD_decompressContinue · {sum(count.values())} calls, {sum(decoded.values()):,} inclusive instructions. bird-boot:ZSTD_decompressBlock_internal.part.0 owns {t.own[PREFIX + 'ZSTD_decompressBlock_internal.part.0']:,}. The branch includes bird-boot:xxh64_update.",
            f"- bird-boot:arriving → bird-boot:unpack · During kernel reads, {count['arriving']} decoder calls, {decoded['arriving']:,} instructions. The last callback skips decoding when no bytes remain on the card command.",
            f"- bird-boot:behind → bird-boot:unpack_behind · During archive reads, {count['behind']} decoder calls, {decoded['behind']:,} instructions. bird-boot:unpack_end calls bird-boot:unpack once after the reads with {count['unpack_end']} further decoder calls. The split depends on modeled progress.",
            "- bird-boot:card_read and bird-boot:unpack → bird-boot:bird_panel_poll · 450 and 463 calls plus one from bird-boot:bird_panel_start. 185 steps. The original panel input returns modeled power mode 0x9c.",
            "- bird-boot:wait_ns · 5,678 requests of 160 ns and 16 of 500 ns, totaling 916.48 us. bird-boot:cpu_voltage asks for 2 us and bird-boot:cpu_clock for 1 and 20 us. No retry delay fired.",
            "- bird-boot:left · Panel guards of 1,000, 10,000 and 5,000 us overlap other work. bird-boot:cpu_clock checks a 700 us ramp. Neither these guards nor card limits of 1,500,000 and 8,000,000 us are fixed sleeps.",
            "- bird-boot:boot → bird-boot:bird_panel_fdt · After loading, 4,299,590 inclusive instructions. bird-boot:bird_panel_mark accounts for 3,763,559. Four compatible-node walks include two initial panel checks. Three bird-boot:fdt_path_offset calls include two searches for /chosen.",
            "- bird-boot:memmove · 31 calls. 412,461 bytes requested between different addresses and 99,933 at equal addresses. bird-boot:cpu_voltage programs the two-wire bus again. bird-boot:card_read reuses the inherited card setup.",
            "",
            "## bird-boot:boot · handoff and gaps",
            "",
            "- bl31:el3_exit → bird-boot:_start · Entry 0x4a000000, EL2h, x0 through x3 zero, card bus four bits wide, processor supply code 40. The tree signature is sampled before overlapping storage is cleared. A missing signature selects a short watchdog restart.",
            "- bird-boot:boot · No read of SPL's 0x20024 size. Two writes and two reads test distinct locations 0x4f000000 and 0x8f000000. The 13 SRAM loads read the completion word and six marks at 0x20068. The marks reach /chosen/bird,spl-ticks.",
            "- bird-boot:leave → linux:entry · Same Image, boot arguments, x0 = 0x4fa00000 and x1 through x3 = 0 as proper:boot_jump_linux. The identical 826,572-byte archive is at 0x4f900000 instead of 0x4ff00000. Both range properties and reservations match their placements.",
            "- bird-boot:boot → linux:entry · Each run preserves its own 256 KiB BL31 region. The two regions already differ on entry. Both keep the crash-log reservation, report 2 GiB, clear the unfinished count and hand over the armed watchdog. Processor supply readback 60. Neither makes a secure call.",
            "- bird-boot:_start and proper:_start · DAIF is 0x3c0 here versus 0x2c0 in U-Boot. U-Boot clears the asynchronous error mask at 0x4a000188. It also programs HCR_EL2 and CPTR_EL2. The experiment inherits those registers with initial values unknown.",
            "- bird-boot:bird_panel_mark → linux:entry · Adds regulator-boot-on and bird,awake-ms. bird-boot:bird_panel_fdt supplies bird,boot-panel. U-Boot alone provides its version, stream, detailed phases and final jump slots. See `q handoff --limit 100` for every changed property. Real panel readiness and later consumption unknown.",
            "- bird-boot:uboot and bird-boot:card_read_slowly · Recovery paths are static only. No fallback bytes placed on this model card. bird-boot:vectors and bird-boot:fault need an exception. bird-boot:place needs a marked kernel, while build 15 supplies ordinary Zstandard.",
            "- bird-boot:bird_panel_finish and bird-boot:ZSTD_customFree · Unexecuted indirect targets unknown. Alternate selector, panel, dictionary and block forms are only possibilities. See functions.tsv for each trigger.",
            "",
            "## bird-boot:load · ranked review, judgment only",
            "",
            "1. bird-boot:load → bird-boot:card_read at 0x4a0012a4. Reuse the first piece after the format check. One serial command, 512 duplicate bytes, three bird-boot:bird_panel_poll calls and 395 inclusive instructions are in this subtree. No exclusive symbol. High risk to pre-panel rejection, fragmented reads and recovery. Keep bird-boot:unpack_kind. Absent from BOOT_AUDIT.",
            "2. bird-boot:bird_panel_mark → bird-boot:fdt_node_offset_by_compatible at 0x4a004408. Carry a validated supply reference from bird-boot:bird_panel_which. One post-read lookup spans 29,470 entries, 15 shared symbols, 1,006,268 instructions. Keep the regulator check and the second lookup after edits. High risk to supply ownership. BOOT_AUDIT 9 covers repeated tree work in general.",
            "3. bird-boot:boot → bird-boot:fdt_path_offset at 0x4a001958. Share the final /chosen lookup with bird-boot:bird_panel_fdt. One walk spans 12,479 entries, 12 shared symbols, 427,236 instructions. Keep a lookup when no panel report runs. Stale offsets could lose the arguments or archive bounds. Related to BOOT_AUDIT 9.",
            "4. bird-boot:fdt_move → bird-boot:memmove at 0x4a00f958. Elide only an equal-address copy after validation. One shared leaf call, 49,524 bytes and 18,605 instructions. Keep size checks and all moves between different addresses. Lower risk, absent from BOOT_AUDIT.",
            "- bird-boot:card_read · Use `q without card_read --site 0x4a0012a4` or the corresponding callee and site above. Subtrees include every observed child. No replacement cost or time saving is known.",
            "",
            "## bird-boot:_start · comparison with BOOT_AUDIT",
            "",
            "- bird-boot:_start · [BOOT_AUDIT](../../BOOT_AUDIT.md#the-whole-start) used source 9e1af582 and a different card model with the same build 15 kernel. It rounded to 310 million, including 73 million waiting. Here all of bird-boot:card_read's own work, including polling, is only 882,434 visits.",
            f"- bird-boot:unpack · {unpack:,} inclusive versus about 231 million unpacking, leaving {other:,} outside that branch and the card routine’s own work versus about 6 million other. Different bucket boundaries, linked code, marks and panel progress prevent exact attribution. The old raw run is unavailable.",
            f"- proper:_start versus bird-boot:_start · {274613943 - s.tape.count:,} fewer EL2 instructions and {t.traffic.below[entry][6] - 6850048:,} more sector bytes in this experiment. Of the instruction difference, {231835643 - sum(decoded.values()):,} are inside the two ZSTD_decompressContinue totals. No estimate of elapsed time.",
            "- bird-boot:_start · The model simulates card delivery, clock lock, power and panel responses, counter increments, cache controls and geometry. Card stalls, exceptions, the optional image format, recovery and physical effects remain untested.",
        ]
    )
    out.extend(provenance(entry, hashes, raw, command))
    return "\n".join(out) + "\n"
