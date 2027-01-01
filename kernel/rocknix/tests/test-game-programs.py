#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The shader preparation format and the startup list. No graphics driver needed."""
from pathlib import Path
import runpy
import tempfile

system = Path(__file__).resolve().parents[3] / "tools/system"
programs = runpy.run_path(str(system / "game-programs.py"))
cases = list(programs["cases"]())
header = programs["header"]
order = programs["order"]


def refuses(call, *args):
    try:
        call(*args)
    except ValueError:
        return
    raise AssertionError(f"{call.__name__} accepted invalid input")


def records():
    for i, (target, _, _, _) in enumerate(cases):
        yield f'#version {target} es\n// vertex "{i}"\n'
        yield f"#version {target} es\n// fragment {i}\n"
        yield "0 2 " if i % 2 else "1 "
        yield "5 " if i % 3 else ""


def test_programs():
    assert len(cases) == len(set(cases)) == 8
    stream = "\0".join([*records(), ""])
    result = header(stream)
    for i, (target, v, f, flat) in enumerate(cases):
        assert result.count(f"target == {target} && flatten == {flat}") >= 1
        assert f"!std::memcmp(vs, {v}," in result and f"!std::memcmp(fs, {f}," in result
        assert f'vertex \\"{i}\\"' in result and f"fragment {i}\\n" in result
    assert "attributes[2], textures[1]" in result
    assert "2, 1, {0, 2}, {5}" in result and "1, 0, {1}, {}" in result
    assert "vs_size == sizeof(" in result and "fs_size == sizeof(" in result
    for bad in (stream[:-1], stream + "x", stream.replace("310 es", "320 es", 1),
                stream.replace("0 2 ", "-1 "), stream.replace("5 ", "4294967296 ")):
        refuses(header, bad)
    original = (system / "retroarch-start.txt").read_text()
    changed = order(original)
    assert "CompilerGLSL" in original
    assert "_ZN11spirv_cross12CompilerGLSL" not in changed
    assert "_ZNK11spirv_cross12CompilerGLSL" not in changed
    assert "_ZL*bird_gl_*" in changed and "gl3_cross_compile_program" in changed
    assert [line for line in original.splitlines() if "CompilerGLSL" not in line] == [
        line for line in changed.splitlines() if "CompilerGLSL" not in line and "bird_gl_" not in line]
    refuses(order, changed)


def test_sources():
    generate = programs["generator"]
    a, b = programs["BEGIN"], programs["END"]
    body = "vertex_compiler.compile();\nfragment_compiler.compile();\n"
    text = "ignore this GL code\n" + a + body + b + "ignore this GL code\n"
    output = generate(text)
    assert "ignore this" not in output and output.count(body) == 1
    assert output.count("if (!translate(") == len(cases)
    for invalid in (text + a, text + b, b + body + a, a + b, body):
        refuses(generate, invalid)
    with tempfile.TemporaryDirectory() as tmp:
        bad = Path(tmp) / "retroarch"
        bad.write_bytes(b"not an executable")
        refuses(programs["check_size"], bad)


if __name__ == "__main__":
    test_programs()
    test_sources()
    print("GL program records, source boundaries and startup names passed")
