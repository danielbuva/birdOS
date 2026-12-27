// SPDX-License-Identifier: GPL-2.0-or-later
// The decoded UV, color, normal and position occupy 36 bytes when
// the decoder skins the vertex. Vary the batches and the index path.
enum { STRIP = 2594 };
typedef struct {
    float w0, w1, u, v;
    unsigned color;
    float nx, ny, nz, x, y, z;
} Weighted;
static Weighted strip[STRIP + 1] __attribute__((aligned(64)));
static unsigned short order[STRIP] __attribute__((aligned(64)));

static void upload_init(void) {
    for (int i = 0; i < STRIP; ++i) {
        float u = (i >> 1) / 1296.0f;
        float v = i & 1;
        float t = (i & 31) / 32.0f;
        strip[i] = (Weighted){t, 1.0f - t, u, v, 0xff000000u | (i * 25013u),
                             0, 0, 1, u * 1.5f - 0.75f, v / 64.0f, 0.25f};
        order[i] = i;
    }
    sceKernelDcacheWritebackAll();
}

static void upload(unsigned frame) {
    static const int lengths[] = {2281, 2594, 2358, 1308};
    const int type = GU_WEIGHT_32BITF | GU_WEIGHTS(2) | GU_TEXTURE_32BITF |
                     GU_COLOR_8888 | GU_NORMAL_32BITF | GU_VERTEX_32BITF;
    ScePspFMatrix4 m = {{1, 0, 0, 0}, {0, 1, 0, 0}, {0, 0, 1, 0}, {0, 0, 0, 1}};
    ScePspFMatrix4 bone = m;
    sceGuSetMatrix(GU_PROJECTION, &m);
    sceGuSetMatrix(GU_VIEW, &m);
    sceGuBoneMatrix(0, &m);
    bone.w.x = ((int)frame - 8) / 256.0f;
    sceGuBoneMatrix(1, &bone);
    sceGuDepthRange(65535, 0);
    sceGuEnable(GU_CLIP_PLANES);
    sceGuShadeModel(GU_SMOOTH);
    // One spike crosses the initial 2 MiB vertex allocation.
    const int groups = frame == 11 ? 32 : 20;
    for (int k = 0; k < groups; ++k) {
        int n = lengths[k & 3];
        m.w.y = (k % 20 - 10) / 12.0f;
        sceGuSetMatrix(GU_MODEL, &m);
        if (k % 20 < 12) {
            sceGuDrawArray(GU_TRIANGLE_STRIP, type, n, 0, strip);
        } else if (k % 20 < 16) {
            sceGuDrawArray(GU_TRIANGLE_STRIP, type | GU_INDEX_16BIT, n, order, strip);
        } else {
            // A bone change can force the first part to decode early.
            sceGuDrawArray(GU_TRIANGLE_STRIP, type, 512, 0, strip);
            bone.w.x += 1.0f / 128.0f;
            sceGuBoneMatrix(1, &bone);
            sceGuDrawArray(GU_TRIANGLE_STRIP, type, n - 512, 0, strip + 512);
        }
    }
}
