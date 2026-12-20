#!/usr/bin/env python3
"""Read birdjump SD observations offline. Emit per-boot JSON for traces or paired timelines."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import runpy
import struct

# sd-phases.patch v1/v2. All times except begin_us are relative to begin_us.
FIELDS = ("lba blocks flags begin_us issue_us ack_us first_us last_us done_us "
          "clear_us gap_start_us gap_end_us after_blocks gap_cpu_us cpu_us end_us "
          "rint idst before after").split()
NONE = 0xffffffff


def phases(raw):
    version, width, total, n, threshold, observed, kept = struct.unpack_from(">7I", raw)
    split = 28 + 4 * width * n
    gap_width = 5 if version == 1 else 7
    if (version not in (1, 2) or width != len(FIELDS) or not n or n != min(64, total) or
            not threshold or kept != min(64, observed) or len(raw) != split + 4 * gap_width * kept):
        raise ValueError("inconsistent SD trace header")
    reads = []
    for values in struct.iter_unpack(f">{width}I", raw[28:split]):
        row = dict(zip(FIELDS, values))
        for key in FIELDS[4:14]:
            if row[key] == NONE:
                row[key] = None
        flags = row.pop("flags")
        row.update(method="dma" if flags & 1 else "pio", safe=bool(flags & 2),
                   recovered=bool(flags & 4), error=bool(flags & 8))
        issue, end = row["issue_us"], row["end_us"]
        if (flags & ~15 or not row["blocks"] or end == NONE or row["cpu_us"] > end or
                (not row["error"] and any(row[k] is None for k in FIELDS[4:9]))):
            raise ValueError("incomplete SD result")
        if issue is None:
            row["before"] = None
        elif issue > end:
            raise ValueError("issue after end")
        for key in FIELDS[5:12]:
            if row[key] is not None and (issue is None or not issue <= row[key] <= end):
                raise ValueError(f"{key} outside transfer")
        progress = [row[k] for k in (FIELDS[6:8] + FIELDS[10:14])]
        if any(v is not None for v in progress):
            first, last, start, stop, pos, cpu = progress
            if (None in progress or not first <= last or not start <= stop <= last or
                    not first <= stop or pos >= row["blocks"] or
                    cpu > min(row["cpu_us"], stop - start)):
                raise ValueError("inconsistent progress interval")
            row["gap_us"] = stop - start
            row["gap_outside_callback_us"] = stop - start - cpu
            # The two events can be sampled in either order.
            if row["done_us"] is not None:
                row["done_minus_last_us"] = row["done_us"] - last
        # A wait with no subsequent progress produces no gap record.
        # Include the time to driver exit, even on a failed first read.
        last = row["last_us"] if row["last_us"] is not None else issue
        row["tail_us"] = end - last if last is not None else None
        if reads:
            prev = reads[-1]
            row["between_us"] = (row["begin_us"] - prev["begin_us"] - prev["end_us"]) & NONE
        row["long_gaps"] = []
        reads.append(row)
    for i, pos, start, stop, cpu, *extra in struct.iter_unpack(f">{gap_width}I", raw[split:]):
        if i >= n:
            raise ValueError("gap outside SD trace")
        row = reads[i]
        if ("gap_us" not in row or not row["issue_us"] <= start <= stop <= row["last_us"] or
                pos >= row["blocks"] or cpu > min(row["cpu_us"], stop - start) or
                not threshold <= stop - start <= row["gap_us"]):
            raise ValueError("inconsistent SD gap")
        sample = None
        if extra:
            when, status = extra
            if when == NONE:
                if status:
                    raise ValueError("SD status without a sample time")
            elif not start + threshold <= when <= stop:
                raise ValueError("SD status outside polling gap")
            else:
                # H616 SMHC_STATUS, 0x003c. Keep the raw value too. DAT0
                # during a data transfer need not represent a busy wait.
                sample = dict(time_us=when, status=status, dma_request=bool(status >> 31),
                              fifo_level=(status >> 17) & 511, data_active=bool(status & 1024),
                              cmd_state=(status >> 4) & 15, fifo_full=bool(status & 8),
                              fifo_empty=bool(status & 4))
        # This measures time outside the callback. The controller can
        # continue transferring, or be stalled, while that code runs.
        row["long_gaps"].append(dict(after_blocks=pos, start_us=start, stop_us=stop,
                                     cpu_us=cpu, outside_callback_us=stop - start - cpu,
                                     sample=sample))
    # Once the command buffer fills the driver no longer counts gaps.
    return dict(source="sd-phases", version=version, total=total, threshold_us=threshold,
                observed_gaps=observed, retained_gaps=kept, omitted_reads=total - n,
                omitted_gaps_in_recorded_reads=observed - kept, reads=reads)


def commands(raw, hz):
    """Legacy cmd-trace records the outer mmc_send_cmd interval only."""
    if not 0 < len(raw) <= 128 * 24 or len(raw) % 24 or hz <= 0:
        raise ValueError("invalid command trace")
    reads = []
    for key, begin, end in struct.iter_unpack(">3Q", raw):
        if not key >> 40 or not begin or (end and end < begin):
            raise ValueError("invalid command interval")
        reads.append(dict(lba=key & ((1 << 40) - 1), blocks=key >> 40,
                          begin_us=round(begin * 1e6 / hz, 3),
                          end_us=round((end - begin) * 1e6 / hz, 3) if end else None))
    # At the old cap no total was retained.
    known = len(reads) < 128
    return dict(source="cmd-trace", total=len(reads) if known else None,
                omitted_reads=0 if known else None, reads=reads)


def annotate_windows(result, sectors):
    """Count aligned regions separately for each request, including rereads.

    A pause is observed between descriptor returns. The card may already
    be ahead of the polling CPU. Report the candidate range, never a
    physical pause address. FIFO observations have different granularity.
    """
    if sectors <= 0:
        raise ValueError("expected a positive region size")
    count = 0
    for row in result["reads"]:
        start, blocks = row["lba"], row["blocks"]
        row["windows"] = 1 + (start + blocks - 1) // sectors - start // sectors
        count += row["windows"]
        if row.get("method") != "dma":
            continue
        for gap in row["long_gaps"]:
            first = start + gap["after_blocks"]
            last = min(start + blocks, first + 128) - 1
            gap["descriptor_lbas"] = [first, last]
            gap["interior_boundaries"] = last // sectors - max(first - 1, start) // sectors
    result.update(window_sectors=sectors, windows_in_recorded_reads=count)


@lru_cache(maxsize=1)
def timing():
    return runpy.run_path(str(Path(__file__).with_name("report.py")))


def file_times(result, raw):
    """Bind only complete command sets to the same boot's getfile intervals."""
    abi = timing()
    hz, *ticks = abi["cells"](raw["bird,boot-ticks"])
    stages = dict(zip(abi["SLOTS"], ticks))
    detail = abi["nested"](raw, hz)
    names = abi["FILES"]
    reads = result["reads"]
    if (not detail or stages["file4"] or result["total"] != len(reads)
            or any(r.get("error") or r.get("recovered") or r["end_us"] is None for r in reads)
            or sum(detail[n + "_commands"] for n in names) != len(reads)):
        raise ValueError("need four files and a complete read trace without retries")
    starts = abi["cells"](raw["bird,boot-detail"])[3:19:4]
    phases = result["source"] == "sd-phases"
    files = {}
    index = 0
    for i, name in enumerate(names):
        count = detail[name + "_commands"]
        group = reads[index:index + count]
        if not count or sum(r["blocks"] for r in group) * 512 != detail[name + "_bytes"]:
            raise ValueError(f"{name} read count or size mismatch")
        start, finish = starts[i], stages[f"file{i}"]
        if phases:
            # The linked timer_get_us multiplies CNTPCT by 10^6 before
            # division. Allow the 32-bit row time to wrap, without guessing
            # across a wrap of the 64-bit intermediate or a full timer cycle.
            start *= 1000000
            finish *= 1000000
            if start >> 64 != finish >> 64:
                raise ValueError("timer conversion wrapped inside file")
            origin = (start % (1 << 64)) // hz
            span = (finish % (1 << 64)) // hz - origin
            if span > NONE:
                raise ValueError("ambiguous file timer")
            offsets = [(r["begin_us"] - origin) & NONE for r in group]
        else:
            # cmd-trace has full counter timestamps rounded to nanoseconds.
            origin = round(start * 1e6 / hz, 3)
            span = round(finish * 1e6 / hz, 3) - origin
            offsets = [r["begin_us"] - origin for r in group]
        last = 0
        for off, r in zip(offsets, group):
            if off < last - .002 or off + r["end_us"] > span + .002:
                raise ValueError(f"command outside {name} or out of order")
            last = off + r["end_us"]
        outer = detail[name + "_mmc"] * 1000
        inner = sum(r["end_us"] for r in group)
        # Each quantized duration can differ by less than one timer unit.
        if inner - outer > count * (1 if phases else .001):
            raise ValueError(f"{name} commands exceed read time")
        files[name] = dict(first_read=index, reads=count, before_first_us=round(offsets[0], 3),
                           read_us=round(outer, 3), commands_us=round(inner, 3),
                           read_outside_commands_us=round(outer - inner, 3))
        index += count
    return files


def timeline(sample):
    """One boot. Keep firmware reads, Linux stages and cumulative I/O separate."""
    steps = sample.get("init_steps_ms") or {}
    keys = ("release_loader", "sysroot_loop_to_storage", "storage_loop_to_ext4",
            "storage_policy", "storage_namespace", "storage_services", "prepare_sysroot",
            "done_to_systemd_banner")
    result = dict(linux_steps_ms={k: steps[k] for k in keys if k in steps},
                  cumulative_tf1=sample.get("tf1_io"))
    metrics = sample.get("metrics") or {}
    result["ready_ms"] = {k: metrics[k] for k in ("usable", "storage_ready", "application_ready")
                          if k in metrics}
    raw = sample.get("uboot_ticks") or {}
    # The harness can supply different files from the mounted system.
    # Only the loader knows their lengths. Keep Linux observations even
    # when these are absent or retries crossed a file boundary.
    lengths = raw.get("bird,boot-file-bytes")
    if not isinstance(lengths, str) or len(lengths) != 80:
        return result
    abi = timing()
    sizes = abi["cells"](lengths)[:4]
    stages = abi["benchmark"]()["parse_uboot_ticks"](raw, sizes)
    if "uboot_initramfs_load" not in stages:
        return result
    hz, *ticks = abi["cells"](raw["bird,boot-ticks"])
    detail = abi["nested"](raw, hz)
    if detail and all(detail[n + "_commands"] for n in abi["FILES"]):
        starts = abi["cells"](raw["bird,boot-detail"])[3:19:4]
        ends = ticks[4:8]
        result["file_reads"] = {
            n: dict(file_bytes=size, ms=detail[n + "_mmc"],
                    from_selector_ms=(start - starts[0]) * 1000 / hz,
                    call_ms=(end - start) * 1000 / hz,
                    sectors=detail[n + "_bytes"] // 512, commands=detail[n + "_commands"])
            for n, size, start, end in zip(abi["FILES"], sizes, starts, ends)}
        clock = abi["literal"](sample.get("boot_clock"))
        if clock and "cntfrq_hz" in clock:
            # Reuse the recorder's boot, release and uncertainty checks.
            # Keep its sample and metrics intact.
            abi["benchmark"]()["pair_boot_clock"](dict(sample, metrics={}), clock)
            if clock["cntfrq_hz"] != hz:
                raise ValueError("boot clock and file counter frequencies differ")
            bounds = [clock[f"counter_minus_boottime_{side}_ns"] * hz for side in ("min", "max")]
            if bounds[0] < ends[-1] * 10**9:
                raise ValueError("Linux clock origin overlaps firmware file reads")
            result["linux_origin_from_selector_ms"] = [
                (ns_ticks - starts[0] * 10**9) / (hz * 10**6) for ns_ticks in bounds]
    return result


def reports(out, labels, sectors=None, files=False, include_timeline=False):
    if sectors is not None and sectors <= 0:
        raise ValueError("expected a positive region size")
    trials = {}
    for line in (out / "trials.jsonl").read_text().splitlines():
        trial = json.loads(line)
        if labels and trial["label"] not in labels:
            continue
        if trial["boot_id"] in trials:
            raise ValueError("duplicate trial")
        trials[trial["boot_id"]] = trial
    samples = {}
    for label in sorted({t["label"] for t in trials.values()}):
        if not label or Path(label).name != label or label == "..":
            raise ValueError("invalid arm name")
        for line in (out / label / "boot.jsonl").read_text().splitlines():
            sample = json.loads(line)
            ident = sample["boot_id"]
            if ident in samples:
                raise ValueError("duplicate boot")
            samples[ident] = (label, sample)
    for ident, trial in trials.items():
        if not (include_timeline or trial.get("sd") or trial.get("cmds")):
            continue
        if not ident or ident not in samples:
            raise ValueError(f"no matching sample for trial {ident}")
        label, sample = samples[ident]
        if label != trial["label"] or not sample.get("valid"):
            raise ValueError(f"unmatched or invalid boot {ident}")
        if trial.get("sd"):
            result = phases(bytes.fromhex(trial["sd"]))
        elif trial.get("cmds"):
            ticks = bytes.fromhex(sample["uboot_ticks"]["bird,boot-ticks"])
            hz, = struct.unpack_from(">Q", ticks)
            result = commands(bytes.fromhex(trial["cmds"]), hz)
        else:
            result = dict(source="untraced", total=None, omitted_reads=None, reads=None)
        if include_timeline:
            result.update(timeline(sample))
        if sectors is not None and result["reads"]:
            annotate_windows(result, sectors)
        if files and result["reads"]:
            result["files"] = file_times(result, sample["uboot_ticks"])
        sd = sample.get("sd_milestones_us")
        if sd and (len(sd) != 3 or not 0 <= sd[0] <= sd[1] <= sd[2]):
            raise ValueError(f"inconsistent SD milestones for {ident}")
        if include_timeline and sd:
            result["sd_milestones_us"] = sd
            disk = sample.get("sd_disk_us")
            if disk is not None:
                if not sd[1] <= disk <= sd[2]:
                    raise ValueError(f"disk announcement outside enumeration for {ident}")
                result["card_to_disk_us"] = disk - sd[1]
                result["disk_to_partitions_us"] = sd[2] - disk
        steps = sample.get("init_steps_ms") or {}
        yield dict(boot_id=ident, label=label, disk_target=sample.get("disk_target"),
                   card_to_partitions_us=sd[2] - sd[1] if sd else None,
                   disk_select_ms=steps.get("disk_select"), disk_check_ms=steps.get("disk_check"),
                   **result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("labels", nargs="*")
    parser.add_argument("--window-sectors", type=int, help="compare gaps with aligned regions of N sectors")
    parser.add_argument("--files", action="store_true", help="match complete traces to the four file calls")
    parser.add_argument("--timeline", action="store_true",
                        help="include untraced controls, file read totals and Linux storage timing")
    args = parser.parse_args()
    try:
        result = list(reports(args.out, args.labels, args.window_sectors, args.files, args.timeline))
    except (KeyError, TypeError, ValueError, OSError, struct.error) as err:
        raise SystemExit(f"SD report unavailable: {err}") from err
    if not result:
        raise SystemExit("No selected trials" if args.timeline else
                         "No SD command traces in the selected trials")
    for item in result:
        print(json.dumps(item))
