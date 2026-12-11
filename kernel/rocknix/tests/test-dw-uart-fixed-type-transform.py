#!/usr/bin/env python3
"""Host contract tests for the fixed RG34XX-SP DesignWare UART type."""

from __future__ import annotations

import importlib.util
import pathlib
import subprocess
import sys
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[3]
TRANSFORM = ROOT / "kernel/rocknix/transform-dw-uart-fixed-type.py"

FIXTURE = """static int dw8250_probe(struct platform_device *pdev)
{
\tif (!data->skip_autocfg)
\t\tdw8250_setup_port(p);

\t/* If we have a valid fifosize, try hooking up DMA */
\tif (p->fifosize) {
\t\tdata->data.dma.rxconf.src_maxburst = p->fifosize / 4;
\t\tdata->data.dma.txconf.dst_maxburst = p->fifosize / 4;
\t\tup->dma = &data->data.dma;
\t}

\tdata->data.line = serial8250_register_8250_port(up);
\tif (data->data.line < 0)
\t\treturn data->data.line;
\treturn 0;
}
"""


def load_transform():
    spec = importlib.util.spec_from_file_location("bird_dw_uart", TRANSFORM)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def expect_refusal(module, source: str, diagnostic: str) -> None:
    try:
        module.transform(source)
    except SystemExit as error:
        assert diagnostic in str(error), error
    else:
        raise AssertionError("source-authority drift was accepted")


def main() -> None:
    module = load_transform()
    result = module.transform(FIXTURE)

    guard = "if (!(p->flags & UPF_FIXED_TYPE)) {"
    assert result.count(guard) == 1
    # The type the device reports today ("is a 16550A"), with the FIFO
    # size, TX load and capabilities uart_config gives it.
    for line in (
        "p->type = PORT_16550A;",
        "p->flags |= UPF_FIXED_TYPE;",
        "p->fifosize = 16;",
        "up->tx_loadsz = 16;",
        "up->capabilities = UART_CAP_FIFO;",
    ):
        assert result.count(line) == 1, line
    # After the DMA hookup (DMA stays off) and before registration
    # (so autoconfig and its mdelay(20) are skipped).
    assert result.index("up->dma = &data->data.dma;") < result.index(guard)
    assert result.index(guard) < result.index("serial8250_register_8250_port(up)")

    expect_refusal(module, result, "already present")
    expect_refusal(
        module,
        FIXTURE.replace("p->fifosize / 4", "p->fifosize / 8"),
        "0 matching anchors",
    )
    expect_refusal(
        module,
        FIXTURE.replace("\tdata->data.line = serial8250_register_8250_port(up);\n", ""),
        "registration authority changed",
    )

    with tempfile.TemporaryDirectory(prefix="bird-dw-uart-test-") as directory:
        path = pathlib.Path(directory) / "8250_dw.c"
        path.write_text(FIXTURE, encoding="utf-8")
        subprocess.run([sys.executable, str(TRANSFORM), str(path)], check=True)
        assert path.read_text(encoding="utf-8") == result

    print("DesignWare UART fixed-type transform tests: PASS")


if __name__ == "__main__":
    main()
