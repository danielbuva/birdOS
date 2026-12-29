// SPDX-License-Identifier: GPL-2.0-or-later
// Small 3D meshes with and without indices. Mix flat depth, sloping depth,
// clipping and whole-object rejection. Texture and lighting state stay off.
enum { TRIANGLES = 48, COUNT = TRIANGLES * 3 };
typedef struct { float x, y, z; } Position;
typedef struct { unsigned color; float nx, ny, nz; Position pos; } Shaded;
static Position flat[COUNT] __attribute__((aligned(64)));
static Position slope[COUNT] __attribute__((aligned(64)));
static Shaded mesh[COUNT] __attribute__((aligned(64)));
static unsigned short indices[COUNT] __attribute__((aligned(64)));
static Position box[8] __attribute__((aligned(64)));

static void mesh_init(void) {
    for (int i = 0; i < COUNT; ++i) {
        int tri = i / 3;
        float x = ((tri % 8) * 4 - 16 + (i % 3 == 1 ? 3 : 0)) / 256.0f;
        float y = ((tri / 8) * 6 - 18 + (i % 3 == 2 ? 5 : 0)) / 256.0f;
        flat[i] = (Position){x, y, 0.25f};
        slope[i] = (Position){x, y, i % 11 ? (i % 5) / 8.0f : -1.25f};
        mesh[i] = (Shaded){0xff000000u | (i * 71239u), x, y, 1.0f, flat[i]};
        indices[i] = (i + 39) % COUNT;
    }
    for (int i = 0; i < 8; ++i)
        box[i] = (Position){i & 1 ? 0.1f : -0.1f, i & 2 ? 0.1f : -0.1f, i & 4 ? 0.75f : -0.75f};
    sceKernelDcacheWritebackAll();
}

static void geometry(unsigned frame) {
    ScePspFMatrix4 m = {{1, 0, 0, 0}, {0, 1, 0, 0}, {0, 0, 1, 0}, {0, 0, 0, 1}};
    sceGuSetMatrix(GU_PROJECTION, &m);
    sceGuSetMatrix(GU_VIEW, &m);
    sceGuDepthRange(60000, 5000);
    sceGuEnable(GU_CLIP_PLANES);
    sceGuShadeModel(GU_SMOOTH);
    for (unsigned k = 0; k < 48; ++k) {
        m.w.x = ((int)(k & 7) * 32 - 112 + (int)(frame & 7)) / 128.0f;
        m.w.y = ((int)(k >> 3) * 40 - 100) / 128.0f;
        if (k % 11 == 0)
            m.w.x += 3.0f;
        sceGuSetMatrix(GU_MODEL, &m);
        sceGuColor(0xff000000u | ((k * 23571 + frame * 421) & 0xffffffu));
        if (k & 4)
            sceGuBeginObject(GU_VERTEX_32BITF, 8, 0, box);
        int n = COUNT - 3 * ((k + frame) & 3);
        switch (k & 3) {
        case 0:
            sceGuDrawArray(GU_TRIANGLES, GU_VERTEX_32BITF, n, 0, flat);
            break;
        case 1:
            sceGuDrawArray(GU_TRIANGLES, GU_VERTEX_32BITF, n, 0, slope);
            break;
        case 2:
            sceGuDrawArray(GU_TRIANGLES, GU_VERTEX_32BITF | GU_INDEX_16BIT, n, indices, slope);
            break;
        case 3:
            sceGuDrawArray(GU_TRIANGLES, GU_COLOR_8888 | GU_NORMAL_32BITF | GU_VERTEX_32BITF |
                           GU_INDEX_16BIT, n, indices, mesh);
            break;
        }
        if (k & 4)
            sceGuEndObject();
    }
}
