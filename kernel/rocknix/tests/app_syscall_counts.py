"""Count ordinary guest calls inside existing first-picture marker PCs.

Only the selected original-fixture tests enable this optional measurement.
The existing bounded trace reader still validates both marker visits,
trace completion, child exit and the instruction count.
"""
from collections import Counter
import re

CALL = re.compile(rb"^\d+\s+([a-zA-Z_][a-zA-Z_0-9]*)\(.*\)\s+=\s+([^\n]+)\n$")

def syscall_parser(trace):
    def parse(source, marks, barrier=None):
        calls = Counter()
        failed = Counter()
        active = False
        def records():
            nonlocal active
            for line in source:
                match = trace.TRACE_LINE.match(line)
                if match:
                    pc = int(match[1],16)
                    if pc == marks["measure_begin"]:
                        active = True
                    elif pc == marks["measure_end"]:
                        active = False
                elif active:
                    call = CALL.fullmatch(line)
                    if not call:
                        raise ValueError("unrecognized in-interval QEMU syscall record: " +
                                         repr(line[:160]))
                    name=call[1].decode("ascii")
                    calls[name] += 1
                    if call[2].startswith(b"-1 errno="):
                        failed[name] += 1
                yield line
        count,_ = trace.trace_count(records(),marks,barrier)
        return count,{"calls":dict(sorted(calls.items())), "failed":dict(sorted(failed.items()))}
    return parse
