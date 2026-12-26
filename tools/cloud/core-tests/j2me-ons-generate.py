#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create original MIDP and ONS input/audio probes into an empty scratch path.

Requires Java 8-compatible javac, or --ecj path/to/ecj.jar plus Java.
ONS generation requires Python fontTools (only to create original TTF).
Generated content is disposable; no upstream ROM, fonts or firmware used.
"""
import argparse
import math
from pathlib import Path
import struct
import subprocess
import tempfile
import wave
import zipfile

# Compile-time API signatures only. The implementation classes supplied by
# the Java compiler are deliberately excluded from the actual content JAR.
STUBS = {
    "midlet/MIDlet.java": """package javax.microedition.midlet;
public abstract class MIDlet {
    protected abstract void startApp();
    protected abstract void pauseApp();
    protected abstract void destroyApp(boolean unconditional);
}
""",
    "lcdui/Displayable.java": """package javax.microedition.lcdui;
public abstract class Displayable {}
""",
    "lcdui/Display.java": """package javax.microedition.lcdui;
public final class Display {
    public static native Display getDisplay(javax.microedition.midlet.MIDlet m);
    public native void setCurrent(Displayable d);
}
""",
    "lcdui/Canvas.java": """package javax.microedition.lcdui;
public abstract class Canvas extends Displayable {
    public static final int FIRE = 8;
    public native void setFullScreenMode(boolean mode);
    public native int getWidth();
    public native int getHeight();
    public native int getGameAction(int code);
    public final native void repaint();
    protected abstract void paint(Graphics g);
    protected void keyPressed(int key) {}
}
""",
    "lcdui/Graphics.java": """package javax.microedition.lcdui;
public final class Graphics {
    public native void setColor(int color);
    public native void fillRect(int x,int y,int w,int h);
}
""",
    "media/Manager.java": """package javax.microedition.media;
public final class Manager {
    public static native void playTone(int note,int duration,int volume) throws Exception;
}
""",
}
MANIFEST = (
    "Manifest-Version: 1.0\r\nMIDlet-Name: BirdDiag\r\n"
    "MIDlet-Version: 1.0\r\nMIDlet-Vendor: birdOS diagnostics\r\n"
    "MIDlet-1: BirdDiag,,BirdDiag\r\n"
    "MicroEdition-Profile: MIDP-2.0\r\n"
    "MicroEdition-Configuration: CLDC-1.1\r\n\r\n"
).encode("ascii")

def make_jar(dst, ecj, javac):
    src = Path(__file__).with_name("j2me-ons-BirdDiag.java")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        classes = root / "classes"
        classes.mkdir()
        unit = root / "BirdDiag.java"
        unit.write_bytes(src.read_bytes())
        units = [unit]
        for name, text in STUBS.items():
            path = root / "javax" / "microedition" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="ascii")
            units.append(path)
        if ecj:
            compiler = ["java", "-jar", str(ecj), "-source", "1.8", "-target", "1.8"]
        else:
            # Works with actual JDK 8 as well as later compilers.
            compiler = [javac, "-source", "8", "-target", "8"]
        subprocess.run(compiler + ["-proc:none", "-g:none", "-d", str(classes)]
                       + list(map(str, units)), check=True)
        with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_STORED) as jar:
            def add(name, data):
                # Fixed timestamps, paths and entry order; the JAR doesn't
                # depend on current time or absolute source directory.
                zi = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                jar.writestr(zi, data)
            add("META-INF/MANIFEST.MF", MANIFEST)
            for cls in sorted(classes.glob("BirdDiag*.class")):
                data = cls.read_bytes()
                assert data[:4] == b"\xca\xfe\xba\xbe"
                assert struct.unpack_from(">H", data, 6)[0] == 52
                add(cls.name, data)
        with zipfile.ZipFile(dst) as jar:
            expected = {"META-INF/MANIFEST.MF", "BirdDiag.class",
                        "BirdDiag$Screen.class"}
            assert set(jar.namelist()) == expected

def bitmap(dst, fired):
    w, h = 320, 240
    rows = bytearray()
    bg = (16, 34, 49)
    bar = (60, 208, 102) if fired else (243, 161, 43)
    foot = (217, 249, 187) if fired else (112, 73, 27)
    for y in reversed(range(h)):
        for x in range(w):
            color = bg
            if 40 <= x < 280 and 40 <= y < 80:
                color = bar
            if 40 <= x < 280 and 200 <= y < 215:
                color = foot
            for i in range(6):
                px = 40 + 40 * i
                py = 120 + 15 * (i % 3)
                if px <= x < px + 26 and py <= y < py + 30:
                    color = (83, 185, 211)
            rows.extend(reversed(color))
    # 320 px * 3 bytes already aligns to 4 bytes.
    header = struct.pack("<2sIHHI", b"BM", 54 + len(rows), 0, 0, 54)
    dib = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0,
                      len(rows), 2835, 2835, 0, 0)
    dst.write_bytes(header + dib + rows)

def diagnostic_wav(dst):
    # Isolated sine pulse, short linear fade at edges to avoid clicks.
    # No melody, external samples or music.
    sample_rate = 22050
    frames = int(sample_rate * 0.350)
    fade = sample_rate // 100
    pcm = bytearray()
    for i in range(frames):
        envelope = min(i, frames - 1 - i, fade) / fade
        sample = round(8000 * envelope * math.sin(2 * math.pi * 440 * i / sample_rate))
        pcm.extend(struct.pack("<h", sample))
    with wave.open(str(dst), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(sample_rate)
        stream.writeframes(pcm)

def original_font(dst):
    # ONS initializes an actual default.ttf even when no text is drawn.
    # This is an original, minimal geometric test font; not a font import.
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    def glyph(points):
        pen = TTGlyphPen(None)
        if points:
            pen.moveTo(points[0])
            for p in points[1:]:
                pen.lineTo(p)
            pen.closePath()
        return pen.glyph()
    order = [".notdef", "space", "marker"]
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(order)
    fb.setupCharacterMap({32: "space", 65: "marker"})
    fb.setupGlyf({
        ".notdef": glyph([(100, 100), (400, 100), (400, 600), (100, 600)]),
        "space": glyph([]),
        "marker": glyph([(50, 0), (300, 700), (550, 0)]),
    })
    fb.setupHorizontalMetrics({g: (600, 0) for g in order})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "BirdDiag Marker",
                       "styleName": "Regular",
                       "uniqueFontIdentifier": "BirdDiag Marker 1",
                       "fullName": "BirdDiag Marker Regular",
                       "psName": "BirdDiagMarker-Regular"})
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-200,
                usWinAscent=800, usWinDescent=200)
    fb.setupPost()
    fb.font["head"].created = fb.font["head"].modified = 3660681600
    fb.font.recalcTimestamp = False
    fb.save(dst)

def make_ons(dst):
    dst.mkdir()
    bitmap(dst / "before.bmp", False)
    bitmap(dst / "after.bmp", True)
    diagnostic_wav(dst / "tone.wav")
    original_font(dst / "default.ttf")
    # click waits for input; the second image persists regardless of a
    # second press. No text rendering, no interpreter-specific assets.
    (dst / "0.txt").write_text(
        ';mode320\n*define\ngame\n*start\n'
        'bg "before.bmp",1\nclick\n'
        'bg "after.bmp",1\ndwave 0,"tone.wav"\n'
        '*hold\nclick\ngoto *hold\n',
        encoding="ascii")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--only", choices=["j2me", "ons", "both"], default="both")
    p.add_argument("--ecj", type=Path)
    p.add_argument("--javac", default="javac")
    a = p.parse_args()
    a.directory.mkdir(parents=True)
    if a.only in ("j2me", "both"):
        make_jar(a.directory / "birddiag.jar", a.ecj, a.javac)
    if a.only in ("ons", "both"):
        make_ons(a.directory / "ons")

if __name__ == "__main__":
    main()
