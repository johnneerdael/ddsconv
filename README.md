# ddsconv — PNG to PS5 `sce_sys` DDS (BC7)

Standalone converter for the four home-screen pictures. No Python packages, no FPKG build, no
ImageMagick/BCnEncoder: it compiles a tiny C++ helper (`png2dds`) from the vendored `stb_image.h` and
`bc7enc`, then writes the exact DX10 BC7 files the PS5 packager wants. Runs on macOS and Linux.

## Why

The UltraPack fPKG builder converts `sce_sys/*.png` to `*.dds` itself, but its 4K BC7 conversion is
single-threaded and took ~20 minutes per picture on a 4-core VM. If a valid `.dds` already sits beside
the PNG, the builder skips it. `png2dds` encodes the same 4K picture in under a second.

## Requirements

- Python 3
- a C++ compiler: macOS `clang++` (install the Xcode command line tools once with
  `xcode-select --install`), or `clang++`/`g++` on Linux.

The first run compiles `png2dds` into `ps5/tools/ddsconv/build/`.

## Usage

```bash
# all four pictures in a sce_sys folder (icon0.png, pic0.png, pic1.png, pic2.png)
python3 ps5/tools/ddsconv/ddsconv.py all /path/to/sce_sys

# one picture beside an sce_sys folder
python3 ps5/tools/ddsconv/ddsconv.py icon0 icon.png /path/to/sce_sys
python3 ps5/tools/ddsconv/ddsconv.py pic0  pic0.png /path/to/sce_sys

# any PNG to any DDS name
python3 ps5/tools/ddsconv/ddsconv.py file in.png out.dds

# check the four DDS files in a folder (header, BC7, size)
python3 ps5/tools/ddsconv/ddsconv.py check /path/to/sce_sys
```

Options (before the subcommand):

```bash
python3 ps5/tools/ddsconv/ddsconv.py --uber 1 all sce_sys   # better quality, a little slower
python3 ps5/tools/ddsconv/ddsconv.py --srgb all sce_sys     # BC7_UNORM_SRGB (DXGI 99)
python3 ps5/tools/ddsconv/ddsconv.py --rebuild all sce_sys  # recompile the helper
```

## Expected files

| file | size | DDS bytes |
|---|---|---|
| `icon0.dds` | 512×512 | 262,292 |
| `pic0.dds` | 3840×2160 | 8,294,548 |
| `pic1.dds` | 3840×2160 | 8,294,548 |
| `pic2.dds` | 3840×2160 | 8,294,548 |

Header: `DDS `, `DX10` FourCC, DXGI 98 (`BC7_UNORM`) or 99 with `--srgb`, one mip, rows top-to-bottom
(no flip). Sides must be multiples of 4.

`ps5/tools/link.sh` copies `icon0.png icon0.dds pic0.png pic1.png pic2.png pic0.dds pic1.dds pic2.dds`
into every new `dist/<title>/sce_sys`, so a normal title build carries them.

## Licenses

- `bc7enc` — Richard Geldreich, MIT or public domain (`BC7ENC-LICENSE.txt`).
- `stb_image` — Sean Barrett, MIT or public domain (`STB-LICENSE.txt`).

`png2dds.cpp` and `ddsconv.py` are GPL-3.0-or-later, like the rest of the port.
