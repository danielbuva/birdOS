#!/usr/bin/env python3
"""Skip the 20 ms 8250 FIFO-size probe on the fixed RG34XX-SP UARTs.

The H700's DesignWare UARTs report no Component Parameter Register, so
dw8250_setup_port() cannot fix the port type and serial8250 autoconfig runs
at registration. Autoconfig's size_fifo() busy-waits mdelay(20) per port to
tell a 16550A from a U6_16550A, which costs about 40 ms of synchronous boot
before /init (ttyS0 and ttyS1 in the 2026-12-11 initcall profile).

This states the answer autoconfig reaches on this hardware instead: a
U6_16550A with a 64-byte FIFO and exactly the capabilities autoconfig
assigns (FIFO | AFE). It runs after the DMA hookup, so DMA stays off exactly
as it is when autoconfig decides the FIFO size later. Ports whose type is
already fixed (CPR present, Octeon) are untouched.
"""

from __future__ import annotations

import argparse
from pathlib import Path


ANCHOR = """\t/* If we have a valid fifosize, try hooking up DMA */
\tif (p->fifosize) {
\t\tdata->data.dma.rxconf.src_maxburst = p->fifosize / 4;
\t\tdata->data.dma.txconf.dst_maxburst = p->fifosize / 4;
\t\tup->dma = &data->data.dma;
\t}
"""

MARKER = "birdOS fixed RG34XX-SP UART type"

REPLACEMENT = ANCHOR + f"""
\t/*
\t * {MARKER}: the H700 UARTs have no CPR, and serial8250
\t * autoconfig would spend mdelay(20) per port in size_fifo() to find
\t * this same U6_16550A. Set what autoconfig assigns and skip it.
\t */
\tif (!(p->flags & UPF_FIXED_TYPE)) {{
\t\tp->type = PORT_U6_16550A;
\t\tp->flags |= UPF_FIXED_TYPE;
\t\tp->fifosize = 64;
\t\tup->tx_loadsz = 64;
\t\tup->capabilities = UART_CAP_FIFO | UART_CAP_AFE;
\t}}
"""


def transform(source: str) -> str:
    if MARKER in source:
        raise SystemExit("DesignWare UART fixed-type policy is already present")
    count = source.count(ANCHOR)
    if count != 1:
        raise SystemExit(
            f"DesignWare UART DMA hookup authority changed ({count} matching anchors)"
        )
    register = "\tdata->data.line = serial8250_register_8250_port(up);\n"
    if source.count(register) != 1 or source.index(ANCHOR) > source.index(register):
        raise SystemExit("DesignWare UART registration authority changed")
    result = source.replace(ANCHOR, REPLACEMENT)
    if result.index(MARKER) > result.index(register):
        raise SystemExit("DesignWare UART fixed type lands after registration")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    original = args.source.read_text(encoding="utf-8")
    args.source.write_text(transform(original), encoding="utf-8")


if __name__ == "__main__":
    main()
