#!/usr/bin/env python3
"""ddsconv - make the PS5 sce_sys DDS files from PNGs, without a package build.

    python3 ps5/tools/ddsconv/ddsconv.py all <sce_sys dir>
    python3 ps5/tools/ddsconv/ddsconv.py icon0 <icon.png> <sce_sys dir>
    python3 ps5/tools/ddsconv/ddsconv.py pic0|pic1|pic2 <picture.png> <sce_sys dir>
    python3 ps5/tools/ddsconv/ddsconv.py file <in.png> <out.dds>
    python3 ps5/tools/ddsconv/ddsconv.py check <sce_sys dir>

Writes DX10 BC7 DDS (DXGI 98; --srgb for 99), 148-byte header, one level. The expected names and
sizes are the retail/FPKG ones:
    icon0.dds  512x512     262,292 bytes
    pic0.dds   3840x2160   8,294,548 bytes
    pic1.dds   3840x2160   8,294,548 bytes
    pic2.dds   3840x2160   8,294,548 bytes

The first run compiles png2dds.cpp + bc7enc.cpp with clang++ (macOS: install the Xcode command line
tools once with `xcode-select --install`; Linux: clang or g++). No pip packages are needed.

SPDX-License-Identifier: GPL-3.0-or-later
"""
import argparse
import os
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.path.join(HERE, "build", "png2dds")
NAMES = ("icon0", "pic0", "pic1", "pic2")
EXPECT = {"icon0": (512, 512), "pic0": (3840, 2160), "pic1": (3840, 2160), "pic2": (3840, 2160)}
DDS_BYTES = {n: 148 + ((w + 3) // 4) * ((h + 3) // 4) * 16 for n, (w, h) in EXPECT.items()}


def die(msg):
    print("ddsconv: " + msg, file=sys.stderr)
    sys.exit(2)


def build(force=False):
    if os.path.isfile(BIN) and not force:
        return BIN
    cxx = shutil.which("clang++") or shutil.which("c++") or shutil.which("g++")
    if not cxx:
        die("no C++ compiler found (macOS: xcode-select --install; Linux: install clang or g++)")
    os.makedirs(os.path.dirname(BIN), exist_ok=True)
    cmd = [cxx, "-O2", "-std=c++17", "-I", HERE, "-o", BIN,
           os.path.join(HERE, "png2dds.cpp"), os.path.join(HERE, "bc7enc.cpp")]
    print("ddsconv: building png2dds with " + os.path.basename(cxx))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.stderr.write(r.stderr[-4000:])
        die("compilation failed")
    return BIN


def png_size(path):
    try:
        with open(path, "rb") as f:
            h = f.read(24)
    except OSError as e:
        die("cannot read %s: %s" % (path, e))
    if len(h) < 24 or h[:8] != b"\x89PNG\r\n\x1a\n" or h[12:16] != b"IHDR":
        die("%s is not a PNG" % path)
    return struct.unpack(">II", h[16:24])


def check_dds(path, name=None):
    """Return a short description, or raise ValueError with what is wrong."""
    with open(path, "rb") as f:
        h = f.read(148)
        size = os.fstat(f.fileno()).st_size
    if len(h) < 148 or h[:4] != b"DDS ":
        raise ValueError("not a DDS")
    if h[84:88] != b"DX10":
        raise ValueError("no DX10 header")
    dxgi = struct.unpack_from("<I", h, 128)[0]
    if dxgi not in (98, 99):
        raise ValueError("DXGI %d, needs BC7 (98/99)" % dxgi)
    height, width = struct.unpack_from("<II", h, 12)
    need = 148 + ((width + 3) // 4) * ((height + 3) // 4) * 16
    if size < need:
        raise ValueError("%d bytes, one BC7 level needs %d" % (size, need))
    if name in EXPECT and (width, height) != EXPECT[name]:
        raise ValueError("%dx%d, %s needs %dx%d" % (width, height, name, *EXPECT[name]))
    return "%dx%d BC7 %s, %d bytes" % (width, height, "sRGB" if dxgi == 99 else "UNORM", size)


def convert(png, dds, srgb=False, uber=0):
    w, h = png_size(png)
    name = os.path.splitext(os.path.basename(dds))[0]
    if name in EXPECT and (w, h) != EXPECT[name]:
        die("%s is %dx%d; %s.dds needs %dx%d" % (png, w, h, name, *EXPECT[name]))
    if w % 4 or h % 4:
        die("%s is %dx%d; BC7 needs sides that are multiples of 4" % (png, w, h))
    cmd = [build(), png, dds, "--uber", str(uber)]
    if srgb:
        cmd.append("--srgb")
    r = subprocess.run(cmd, text=True)
    if r.returncode:
        die("conversion failed: %s" % png)
    try:
        print("  %-10s %s" % (os.path.basename(dds), check_dds(dds, name)))
    except ValueError as e:
        die("%s: %s" % (dds, e))


def cmd_all(args):
    d = args.dir
    todo = 0
    for name in NAMES:
        png = os.path.join(d, name + ".png")
        if os.path.isfile(png):
            convert(png, os.path.join(d, name + ".dds"), args.srgb, args.uber)
            todo += 1
    if not todo:
        die("no icon0.png/pic0.png/pic1.png/pic2.png in " + d)


def cmd_check(args):
    bad = 0
    for name in NAMES:
        p = os.path.join(args.dir, name + ".dds")
        if not os.path.isfile(p):
            print("  %-10s MISSING" % (name + ".dds"))
            bad += 1
            continue
        try:
            print("  %-10s %s" % (name + ".dds", check_dds(p, name)))
        except ValueError as e:
            print("  %-10s FAIL: %s" % (name + ".dds", e))
            bad += 1
    return 1 if bad else 0


def main(argv=None):
    p = argparse.ArgumentParser(description="PNG to PS5 sce_sys DDS (DX10 BC7).")
    p.add_argument("--srgb", action="store_true", help="write BC7_UNORM_SRGB (DXGI 99) instead of UNORM (98)")
    p.add_argument("--uber", type=int, default=0, help="bc7enc quality 0 (fast) to 4 (slow); default 0")
    p.add_argument("--rebuild", action="store_true", help="recompile the helper")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("all", help="convert icon0/pic0/pic1/pic2.png beside their .dds")
    a.add_argument("dir")
    a.set_defaults(fn=cmd_all)

    for name in NAMES:
        c = sub.add_parser(name, help="convert one %s.png" % name)
        c.add_argument("png")
        c.add_argument("dir", nargs="?", default=".", help="destination folder (default: current)")
        c.set_defaults(fn=lambda a, n=name: convert(a.png, os.path.join(a.dir, n + ".dds"), a.srgb, a.uber))

    f = sub.add_parser("file", help="convert any PNG to any DDS name")
    f.add_argument("png")
    f.add_argument("dds")
    f.set_defaults(fn=lambda a: convert(a.png, a.dds, a.srgb, a.uber))

    c = sub.add_parser("check", help="check the four DDS files in a folder")
    c.add_argument("dir")
    c.set_defaults(fn=cmd_check)

    a = p.parse_args(argv)
    build(force=a.rebuild)
    if a.cmd == "check":
        return cmd_check(a)
    a.fn(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
