/* TotK 1.4.3. Both ui2d builders take the BFLYT buffer in x3. Keep the
 * archive selected by Recomp and only substitute the original equipment card. */
#include "qol.h"

enum {
    CardSize = 11892, Sections = 91, Materials = 36,
    MatStart = 764, MatSize = 3036, Insert = 9148, /* N_Born_00 closing pae1 */
    Bars = 3, MatEntry = 44, Picture = 136, NewOffsets = Bars * 4,
    MatGrowth = NewOffsets + Bars * MatEntry,
    Growth = MatGrowth + Bars * Picture
};

/* The parser retains pointers to resource sections. Publish a single immutable
 * copy, independent of archive lifetime and shared by all card instances. */
static _Alignas(64) uint8_t card[CardSize + Growth];
static unsigned state;

static uint32_t read32(const uint8_t *p) {
    uint32_t value;
    __builtin_memcpy(&value, p, sizeof(value));
    return value;
}

static void put32(uint8_t *p, uint32_t value) {
    __builtin_memcpy(p, &value, sizeof(value));
}

static void putf(uint8_t *p, float value) {
    __builtin_memcpy(p, &value, sizeof(value));
}

static void copy(uint8_t *out, const uint8_t *in, unsigned count) {
    for (unsigned i = 0; i < count; ++i) out[i] = in[i];
}

static int original_card(const uint8_t *data) {
    static const char name[] = "PaIconBtnLight_01";
    if (!data || read32(data) != 0x54594c46 || read32(data + 12) != CardSize) return 0;
    for (unsigned i = 0; i < sizeof(name); ++i)
        if (data[48 + i] != (uint8_t)name[i]) return 0;

    /* Exact revision guard. Other mods' layouts, including an existing set
     * of bars, must pass through untouched even when their names match. */
    uint64_t hash = 14695981039346656037ull;
    for (unsigned i = 0; i < CardSize; ++i)
        hash = (hash ^ data[i]) * 1099511628211ull;
    return hash == 0xbfd1faf1964205e2ull;
}

static void add_bar(uint8_t *mat, uint8_t *pic, unsigned i) {
    static const char names[Bars][12] = {"P_DuraTrack", "P_DuraFill", "P_DuraLow"};
    static const uint8_t colors[Bars][4] = {
        {23, 23, 18, 255}, {192, 220, 202, 255}, {244, 174, 68, 255}
    };
    copy(mat, (const uint8_t *)names[i], sizeof(names[i]));
    put32(mat + 32, 0x08040200); /* solid RGBA, no textures */
    copy(mat + 40, colors[i], 4);

    put32(pic, 0x31636970); /* pic1 */
    put32(pic + 4, Picture);
    pic[9] = 1; /* hidden, left origin, centered parent */
    pic[10] = 255;
    copy(pic + 12, (const uint8_t *)names[i], sizeof(names[i]));
    putf(pic + 44, -8.0f);
    putf(pic + 48, 68.0f);
    putf(pic + 68, 1.0f);
    putf(pic + 72, 1.0f);
    putf(pic + 76, 74.0f);
    putf(pic + 80, 4.0f);
    for (unsigned v = 0; v < 4; ++v) {
        put32(pic + 84 + 4 * v, 0xffffffffu);
        putf(pic + 104 + 8 * v, (float)(v & 1));
        putf(pic + 108 + 8 * v, (float)(v >> 1));
    }
    pic[100] = (uint8_t)(Materials + i);
    pic[102] = 1; /* UV set */
}

static void build_card(const uint8_t *data) {
    const unsigned first = MatStart + 12 + Materials * 4;
    const unsigned end = MatStart + MatSize;
    copy(card, data, first);
    copy(card + first + NewOffsets, data + first, end - first);
    copy(card + end + MatGrowth, data + end, Insert - end);
    copy(card + Insert + Growth, data + Insert, CardSize - Insert);
    put32(card + 12, sizeof(card));
    card[16] = Sections + Bars;
    put32(card + MatStart + 4, MatSize + MatGrowth);
    card[MatStart + 8] = Materials + Bars;
    uint8_t *offsets = card + MatStart + 12;
    for (unsigned i = 0; i < Materials; ++i)
        put32(offsets + i * 4, read32(offsets + i * 4) + NewOffsets);
    for (unsigned i = 0; i < Bars; ++i) {
        unsigned offset = MatSize + NewOffsets + i * MatEntry;
        put32(offsets + (Materials + i) * 4, offset);
        add_bar(card + MatStart + offset, card + Insert + MatGrowth + i * Picture, i);
    }
}

static void layout_entry(QolContext *ctx) {
    const uint8_t *data = (const uint8_t *)(uintptr_t)ctx->x[3];
    if (!original_card(data)) return;
    if (__atomic_load_n(&state, __ATOMIC_ACQUIRE) != 2) {
        unsigned expected = 0;
        if (__atomic_compare_exchange_n(&state, &expected, 1, 0, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) {
            build_card(data);
            __atomic_store_n(&state, 2, __ATOMIC_RELEASE);
        } else {
            while (__atomic_load_n(&state, __ATOMIC_ACQUIRE) != 2) {}
        }
    }
    ctx->x[3] = (uintptr_t)card;
}

void install_layout(void) {
    qol_inline(0x10c58e0, layout_entry);
    qol_inline(0x0032850, layout_entry);
}
