// png2dds - PNG to DDS (DX10 BC7) for the PS5 title's sce_sys pictures.
//
//   png2dds <in.png> <out.dds> [--srgb] [--uber 0..4]
//
// The FPKG builder wants icon0.dds (512x512) and pic0/pic1/pic2.dds (3840x2160) as DX10 BC7
// (DXGI 98, or 99 for --srgb), 148-byte header. This writes exactly that: same byte count as the
// builder's own conversion, without needing ImageMagick/BCnEncoder or a full package build.
//
// Uses stb_image (public domain) and bc7enc (MIT or public domain, see BC7ENC-LICENSE.txt).
// Build: clang++ -O2 -std=c++17 png2dds.cpp bc7enc.cpp -o png2dds
//
// SPDX-License-Identifier: GPL-3.0-or-later
#define STB_IMAGE_IMPLEMENTATION
#include "stb_image.h"

#include "bc7enc.h"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

namespace {

uint8_t* g_out = nullptr;

void put32(uint8_t* p, uint32_t v) {
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16);
    p[3] = (uint8_t)(v >> 24);
}

int usage() {
    std::fprintf(stderr, "usage: png2dds <in.png> <out.dds> [--srgb] [--uber 0..4]\n");
    return 2;
}

}  // namespace

int main(int argc, char** argv) {
    std::string in, out;
    bool srgb = false;
    int uber = 0;
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i];
        if (a == "--srgb") {
            srgb = true;
        } else if (a == "--uber" && i + 1 < argc) {
            uber = std::atoi(argv[++i]);
            if (uber < 0) uber = 0;
            if (uber > 4) uber = 4;
        } else if (a.rfind("--", 0) == 0) {
            std::fprintf(stderr, "png2dds: unknown option %s\n", a.c_str());
            return usage();
        } else if (in.empty()) {
            in = a;
        } else if (out.empty()) {
            out = a;
        } else {
            return usage();
        }
    }
    if (in.empty() || out.empty()) return usage();

    int w = 0, h = 0, n = 0;
    uint8_t* px = stbi_load(in.c_str(), &w, &h, &n, 4);
    if (!px) {
        std::fprintf(stderr, "png2dds: %s: %s\n", in.c_str(), stbi_failure_reason());
        return 1;
    }
    if (w <= 0 || h <= 0) {
        std::fprintf(stderr, "png2dds: %s: empty image\n", in.c_str());
        stbi_image_free(px);
        return 1;
    }

    const uint32_t bw = (uint32_t)((w + 3) / 4), bh = (uint32_t)((h + 3) / 4);
    const size_t data = (size_t)bw * bh * 16;
    g_out = (uint8_t*)std::malloc(148 + data);
    if (!g_out) {
        std::fprintf(stderr, "png2dds: out of memory\n");
        stbi_image_free(px);
        return 1;
    }
    std::memset(g_out, 0, 148);
    std::memcpy(g_out, "DDS ", 4);
    put32(g_out + 4, 124);                                                   // dwSize
    put32(g_out + 8, 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000);                    // CAPS|HEIGHT|WIDTH|PIXELFORMAT|LINEARSIZE
    put32(g_out + 12, (uint32_t)h);
    put32(g_out + 16, (uint32_t)w);
    put32(g_out + 20, (uint32_t)data);                                        // pitchOrLinearSize (top mip)
    put32(g_out + 24, 0);                                                     // depth
    put32(g_out + 28, 1);                                                     // mip count
    put32(g_out + 76, 32);                                                    // DDS_PIXELFORMAT.dwSize
    put32(g_out + 80, 0x4);                                                   // DDPF_FOURCC
    std::memcpy(g_out + 84, "DX10", 4);
    put32(g_out + 108, 0x1000);                                               // DDSCAPS_TEXTURE
    put32(g_out + 128, srgb ? 99u : 98u);                                     // BC7_UNORM(_SRGB)
    put32(g_out + 132, 3);                                                    // D3D10_RESOURCE_DIMENSION_TEXTURE2D
    put32(g_out + 140, 1);                                                    // arraySize

    bc7enc_compress_block_init();
    bc7enc_compress_block_params params;
    bc7enc_compress_block_params_init(&params);   // sets the mode mask and the perceptual weights
    params.m_uber_level = (uint32_t)uber;

    uint8_t block[64];
    uint8_t* dst = g_out + 148;
    for (uint32_t by = 0; by < bh; by++) {
        for (uint32_t bx = 0; bx < bw; bx++) {
            for (uint32_t y = 0; y < 4; y++) {
                const int sy = std::min((int)(by * 4 + y), h - 1);
                for (uint32_t x = 0; x < 4; x++) {
                    const int sx = std::min((int)(bx * 4 + x), w - 1);
                    std::memcpy(block + (y * 4 + x) * 4, px + ((size_t)sy * w + sx) * 4, 4);
                }
            }
            bc7enc_compress_block(dst, block, &params);
            dst += 16;
        }
    }

    FILE* f = std::fopen(out.c_str(), "wb");
    if (!f) {
        std::fprintf(stderr, "png2dds: cannot write %s\n", out.c_str());
        std::free(g_out);
        stbi_image_free(px);
        return 1;
    }
    const bool ok = std::fwrite(g_out, 1, 148 + data, f) == 148 + data;
    std::fclose(f);
    std::free(g_out);
    stbi_image_free(px);
    if (!ok) {
        std::fprintf(stderr, "png2dds: short write to %s\n", out.c_str());
        return 1;
    }
    std::printf("png2dds: %s (%dx%d) -> %s (%zu bytes, BC7 %s)\n", in.c_str(), w, h, out.c_str(), 148 + data,
                srgb ? "sRGB" : "UNORM");
    return 0;
}
