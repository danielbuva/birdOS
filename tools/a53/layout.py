"""Read-only A64 layout and ARM user ELF mappings. Addresses are link addresses or FIT offsets."""
import argparse
import hashlib
from importlib import import_module
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_pages(blob):
    """Union of 4 KiB PT_LOAD ranges. No section table or target execution."""
    if len(blob) < 52 or blob[:4] != b'\x7fELF' or blob[5:7] != b'\1\1':
        raise ValueError("need little-endian ARM ELF")
    kind, machine = struct.unpack_from("<HH", blob, 16)
    if kind not in (2, 3):
        raise ValueError("need a linked executable or shared object")
    if (blob[4], machine) == (2, 183) and len(blob) >= 64:
        bits, entry = 64, struct.Struct("<IIQQQQQQ")
        table, = struct.unpack_from("<Q", blob, 32)
        header, stride, count = struct.unpack_from("<HHH", blob, 52)
    elif (blob[4], machine) == (1, 40):
        bits, entry = 32, struct.Struct("<8I")
        table, = struct.unpack_from("<I", blob, 28)
        header, stride, count = struct.unpack_from("<HHH", blob, 40)
    else:
        raise ValueError("need AArch64 or ARM ELF")
    if (header != (64 if bits == 64 else 52) or table < header or
            stride != entry.size or not 0 < count < 0xffff or table + stride * count > len(blob)):
        raise ValueError("bad ELF program headers")

    def union(ranges):
        total = end = 0
        for start, stop in sorted(ranges):
            total += max(0, stop - max(start, end))
            end = max(end, stop)
        return total

    spans = {key: [] for key in ("mapped", "file", "executable", "writable")}
    loads = []
    for i in range(count):
        fields = entry.unpack_from(blob, table + i * stride)
        if fields[0] != 1:
            continue
        if bits == 64:
            _, flags, offset, pc, _, size, mem, align = fields
        else:
            _, offset, pc, _, size, mem, flags, align = fields
        if (size > mem or offset + size > len(blob) or pc + mem > 1 << bits or
                align & (align - 1) or (pc - offset) % max(4096, align)):
            raise ValueError("invalid PT_LOAD extent or alignment")
        if not mem:
            continue
        span = pc // 4096, (pc + mem + 4095) // 4096
        spans["mapped"].append(span)
        if size:
            spans["file"].append((offset // 4096, (offset + size + 4095) // 4096))
        if flags & 1:
            spans["executable"].append(span)
        if flags & 2:
            spans["writable"].append(span)
        loads.append(dict(offset=offset, address=pc, flags=flags, file_bytes=size,
                          memory_bytes=mem, pages=span[1] - span[0],
                          tail_bytes=span[1] * 4096 - pc - mem))
    if not loads:
        raise ValueError("no nonempty PT_LOAD ranges")
    return dict(sha256=sha(blob), bits=bits, file_bytes=len(blob), loads=loads,
                **{key + "_pages": union(ranges) for key, ranges in spans.items()})


def page_comparison(blob, before=None):
    current = load_pages(blob)
    if before is None:
        return current
    baseline = load_pages(before)
    if baseline["bits"] != current["bits"]:
        raise ValueError("compare the same ABI")
    return dict(before=baseline, after=current,
                delta={key: current[key] - baseline[key] for key in current
                       if key == "file_bytes" or key.endswith("_pages")})


def zero_pages(load):
    # A mixed data/BSS page still has file bytes. Count only whole pages
    # past the file extent, excluding the unmapped end of the last page.
    data = load["file_bytes"]
    backed = ((load["address"] % 4096 + data + 4095) // 4096) if data else 0
    return load["pages"] - backed


def observed_loads(plan, read_flags):
    """Read masked pagemap flags from a caller-owned snapshot, never PFNs."""
    if sum(seg["pages"] for seg in plan["loads"]) != plan["mapped_pages"]:
        raise ValueError("overlapping virtual pages")
    result = []
    for seg in plan["loads"]:
        n = seg["pages"]
        values = list(read_flags(seg["address"] // 4096, n))
        if len(values) != n or any(type(x) != int or not 0 <= x < 6 for x in values):
            raise ValueError("bad masked page flags")
        zero = zero_pages(seg)
        result.append(dict(pages=n, flags=seg["flags"], zerofill=zero,
                           present=sum(x >= 4 for x in values),
                           file_present=values.count(5), swap=sum(bool(x & 2) for x in values),
                           zerofill_present=sum(x >= 4 for x in values[n - zero:])))
    return result


def resident_stages(plan, rows):
    """Summarize one repeated stopped probe, separately from elapsed trials."""
    from statistics import median

    def count(row, field):
        value = row[field]
        if type(value) != int or value < 0:
            raise ValueError(f"bad {field}")
        return value

    if not rows or not plan["loads"] or sum(s["pages"] for s in plan["loads"]) != plan["mapped_pages"]:
        raise ValueError("need observations and disjoint virtual load ranges")
    series = {}
    identity = None
    seen = set()
    for row in rows:
        trial = count(row, "iteration")
        stages = tuple(s["stage"] for s in row["stages"])
        if stages not in (("metadata", "defaults"), ("metadata", "init", "loaded", "played")):
            raise ValueError("incomplete page observations")
        current = (row["boot"], row["core"], row["text"], stages, row.get("workload", "metadata"))
        if (row["mode"] != "observe" or row["hash"] != plan["sha256"] or
                "ns" in row or "cpu_ns" in row or
                trial in seen or (identity is not None and current != identity) or
                not all(isinstance(x, str) and x for x in current[:3]) or
                (len(stages) == 4 and not re.fullmatch("[a-f0-9]{64}", current[4]))):
            raise ValueError("mixed, timed or duplicate page observations")
        identity = current
        seen.add(trial)
        for stage in row["stages"]:
            proc = stage["process"]
            data = {key + "_KiB": count(proc, key) for key in
                    ("Rss", "Pss", "Anonymous", "Private_Dirty", "Swap")}
            if (len(stage["regions"]) != len(plan["loads"]) or
                    any(proc[k] > proc["Rss"] for k in ("Pss", "Anonymous", "Private_Dirty"))):
                raise ValueError("inconsistent process totals")
            data.update(present=0, executable=0, writable=0, file_or_shared=0,
                        zero_present=0, swapped=0)
            for seg, r in zip(plan["loads"], stage["regions"]):
                n, zero = seg["pages"], zero_pages(seg)
                present = count(r, "present")
                zpresent = count(r, "zerofill_present")
                swapped = count(r, "swap")
                file_present = count(r, "file_present")
                if (count(r, "pages") != n or count(r, "flags") != seg["flags"] or
                        count(r, "zerofill") != zero or zpresent > min(zero, present) or
                        present - zpresent > n - zero or present + swapped > n or file_present > present):
                    raise ValueError("page counts disagree with ELF")
                data["present"] += present
                data["zero_present"] += zpresent
                data["swapped"] += swapped
                data["file_or_shared"] += file_present
                if seg["flags"] & 1:
                    data["executable"] += present
                if seg["flags"] & 2:
                    data["writable"] += present
            for key, value in data.items():
                series.setdefault(stage["stage"], {}).setdefault(key, []).append(value)
    return dict(n=len(seen), boot=identity[0], core=identity[1], workload=identity[4],
                zero_pages=sum(map(zero_pages, plan["loads"])),
                stages={stage: {key: [median(values), min(values), max(values)]
                                for key, values in groups.items()} for stage, groups in series.items()})


def text_sections(blob):
    """Keep the address of each linked text section, including sunxi U-Boot's second one."""
    if blob[:6] != b'\x7fELF\x02\x01' or blob[18:20] != b'\xb7\0':
        raise ValueError("need little-endian ELF64 AArch64")
    table, = struct.unpack_from("<Q", blob, 40)
    stride, count, names = struct.unpack_from("<HHH", blob, 58)
    if stride != 64 or not 0 < names < count:
        raise ValueError("bad ELF section headers")
    sections = [struct.unpack_from("<IIQQQQIIQQ", blob, table + i * stride)
                for i in range(count)]

    def name(index, offset):
        pos = sections[index][4] + offset
        return blob[pos:blob.index(b'\0', pos)].decode()

    functions = {}
    text = {}
    mapping = {}
    for index, section in enumerate(sections):
        label, kind, flags, address, offset, size, link, _, _, step = section
        label = name(names, label)
        if label in (".text", ".text_rest") and kind == 1 and flags & 4:
            if not size or offset + size > len(blob) or label in text:
                raise ValueError(f"invalid {label}")
            text[label] = address, blob[offset:offset + size], mapping.setdefault(index, {})
        if kind in (2, 11) and step == 24:
            for pos in range(offset, offset + size, step):
                key, info, _, defined, pc, length = struct.unpack_from("<IBBHQQ", blob, pos)
                symbol = name(link, key)
                if defined and info == 0 and symbol.partition(".")[0] in ("$x", "$d"):
                    mapping.setdefault(defined, {})[pc] = symbol[1] == "x"
                if defined and (info & 15 == 2 or symbol.endswith(("_decode", "_copy"))):
                    functions[symbol] = [pc, length]
    if ".text" not in text:
        raise ValueError("missing .text")
    return text, functions


def elf(blob):
    """The copy-loop check indexes a single contiguous .text by address."""
    text, functions = text_sections(blob)
    pc, code, _ = text[".text"]
    return pc, code, functions


def code_ranges(base, data, mapping):
    """AArch64 ELF $d and $x mark data and instructions within executable sections."""
    start = base
    for pc, is_code in sorted(mapping.items()):
        if not base <= pc <= base + len(data):
            raise ValueError("mapping symbol outside text section")
        if is_code and start is None:
            start = pc
        elif not is_code and start is not None:
            yield start, data[start - base:pc - base]
            start = None
    if start is not None:
        yield start, data[start - base:]


def branches(code, base):
    """Direct targets only. Backward edges include non-loop control flow."""
    targets, back, calls = set(), set(), set()
    for i, (word,) in enumerate(struct.iter_unpack("<I", code)):
        pc = base + 4 * i
        if word & 0x7c000000 == 0x14000000:  # B / BL
            bits, field = 26, word
        elif word & 0xff000010 == 0x54000000 or word & 0x7e000000 == 0x34000000:
            bits, field = 19, word >> 5  # B.cond / CBZ / CBNZ
        elif word & 0x7e000000 == 0x36000000:
            bits, field = 14, word >> 5  # TBZ / TBNZ
        else:
            continue
        sign = 1 << (bits - 1)
        dest = pc + 4 * ((field & (sign - 1)) - (field & sign))
        if bits == 26 and word >> 31:
            calls.add(dest)
        else:
            targets.add(dest)
            if dest < pc:
                back.add(dest)
    return dict(targets=sorted(targets), backward=sorted(back), calls=sorted(calls))


def inspect(path):
    blob = path.read_bytes()
    text, functions = text_sections(blob)
    edges = dict(targets=set(), backward=set(), calls=set())
    ranges = {}
    for name, (base, data, mapping) in text.items():
        ranges[name] = dict(pc=base, bytes=len(data), text=sha(data))
        # Decode at link addresses. Concatenation would shift the driver
        # by the size of the gap before .text_rest.
        for pc, code in code_ranges(base, data, mapping):
            for key, values in branches(code, pc).items():
                edges[key].update(values)
    result = dict(sha256=sha(blob), size=len(blob), functions=functions, **ranges[".text"],
                  **{k: sorted(v) for k, v in edges.items()})
    if len(ranges) > 1:
        result["sections"] = ranges
        result["bytes"] = sum(r["bytes"] for r in ranges.values())
        result["text"] = sha(json.dumps(ranges, sort_keys=True).encode())
    return result


def hints(path):
    """Static proxies for scheduling experiments, never inferred PMU counts."""
    tool = shutil.which("llvm-objdump") or "/opt/homebrew/opt/llvm/bin/llvm-objdump"
    dump = subprocess.check_output([tool, "-d", "--no-show-raw-insn", path], text=True)
    stack = load_use = vectors = adjacent = 0
    last_load = last_alu = None
    for line in dump.splitlines():
        match = re.match(r"\s*[0-9a-f]+:\s+(\S+)\s*(.*)", line)
        if not match:
            continue
        op, args = match.groups()
        registers = re.findall(r"\b[wx](\d+)\b", args)
        stack += int("[sp" in args and op.startswith(("ld", "st")))
        vectors += int(bool(re.search(r"\b[qv]\d+", args)))
        if last_load in registers[1:]:
            load_use += 1
        last_load = registers[0] if registers and op.startswith("ld") else None
        alu = op in ("add", "sub", "and", "orr", "eor", "lsl", "lsr", "mov")
        if alu and registers and last_alu and last_alu not in registers:
            adjacent += 1
        last_alu = registers[0] if alu and registers else None
    return dict(stack_refs=stack, possible_load_use=load_use,
                vector_refs=vectors, adjacent_alu=adjacent)


def summary(name, report, profiles):
    key = report["sha256"]
    ref = profiles.get(name)
    status = ("unreviewed" if not ref else
              "reviewed bytes" if key == ref["sha256"] else "changed, remeasure")
    edges = report["backward"]
    where = f"@0x{report['pc']:x}"
    if "sections" in report:
        where = " ".join(f"{name}@0x{part['pc']:x}" for name, part in report["sections"].items())
    return (f"A53 {name} {key[:12]} text={report['bytes']} {where} "
            f"backward targets mod8=0/4 {sum(x % 8 == 0 for x in edges)}/"
            f"{sum(x % 8 == 4 for x in edges)} ({status})")


def headroom(directory, profiles):
    sys.path.insert(0, str(HERE.parents[1] / "kernel/uboot-fast"))
    bench = import_module("bench-decoder")
    for mode, (offset, _) in bench.OFFSETS.items():
        blob = (directory / (mode + ".bin")).read_bytes()
        image = bench.proper(mode, blob)
        symbols = (directory / (mode + ".map")).read_text().splitlines()
        found = False
        for line in symbols:
            start, size, _, name = line.split()
            pc, length = int(start, 16) - 0x4a000000, int(size, 16)
            if not 0 <= pc < pc + length <= len(image):
                raise ValueError("invalid U-Boot map")
            if name == "ulz4fn":
                if pc != offset:
                    raise ValueError("decoder offset changed")
                found = True
            entry = dict(sha256=sha(blob), bytes=length, pc=pc,
                         **branches(image[pc:pc + length], pc))
            print(summary(mode + "/" + name, entry, profiles))
        if not found:
            raise ValueError("missing decoder symbol")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("binary", type=Path)
    parser.add_argument("--detail", action="store_true")
    parser.add_argument("--against", type=Path, help="control binary for pages")
    parser.add_argument("--resident", type=Path, help="one stopped core series (JSON lines)")
    args = parser.parse_args()
    if args.name == "pages":
        try:
            if args.resident and args.against:
                parser.error("observe one binary at a time")
            report = page_comparison(args.binary.read_bytes(),
                                     args.against.read_bytes() if args.against else None)
            if args.resident:
                rows = [json.loads(line) for line in args.resident.read_text().splitlines()]
                report["resident"] = resident_stages(report, rows)
            print(json.dumps(report, sort_keys=True, indent=2))
        except (OSError, ValueError, KeyError, TypeError) as error:
            parser.error(str(error))
        sys.exit()
    if args.against or args.resident:
        parser.error("--against and --resident require pages")
    profiles = json.loads((HERE / "profiles.json").read_text())
    if args.name == "headroom":
        headroom(args.binary, profiles)
        sys.exit()
    result = inspect(args.binary)
    print(summary(args.name, result, profiles))
    if args.detail:
        print(json.dumps(dict(**result, **hints(args.binary)), sort_keys=True))
