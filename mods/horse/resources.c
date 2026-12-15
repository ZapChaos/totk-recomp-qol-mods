// Game 1.4.3. Keep the game's file handles, dictionary, decoder, allocator and
// ownership. Rebuild the selected resource only after a successful native load.
#include "qol.h"
#include "horse_delta.inc"
#include <stdatomic.h>

static uint8_t buffer[HORSE_DELTA_MAX_DST];
static atomic_flag busy = ATOMIC_FLAG_INIT;
static atomic_uint tables;
enum { TABLE_SETTING = 1, TABLE_INFO = 2, BOTH_READY = 3, REJECT_FLOW = ~0u };

static void trace(const char *s) {
#if defined(__aarch64__)
    register size_t n __asm__("x1") = strlen(s);
    register uintptr_t p __asm__("x0") = (uintptr_t)s;
    __asm__ volatile("svc 0x27" : "+r"(p), "+r"(n) :: "memory");
#else
    (void)s;
#endif
}

static uint32_t hash(const uint8_t *p, unsigned n) {
    uint32_t h = 2166136261u;
    while (n--) h = (h ^ *p++) * 16777619u;
    return h;
}

static int operand(const uint8_t **pos, const uint8_t *end, unsigned *out) {
    unsigned value = 0;
    for (unsigned shift = 0; shift <= 28 && *pos < end; shift += 7) {
        uint8_t b = *(*pos)++;
        if (shift == 28 && b > 15) return 0;
        value |= (unsigned)(b & 127) << shift;
        if (!(b & 128)) {
            *out = value;
            return 1;
        }
    }
    return 0;
}

static int decode(const uint8_t *src, unsigned size, uint8_t *out, unsigned left,
                  const uint8_t *p, const uint8_t *end, int shared) {
    while (p < end) {
        unsigned tag, offset;
        if (!operand(&p, end, &tag)) return 0;
        unsigned n = tag >> 1;
#if HORSE_DELTA_SHARED_SIZE
        if (!tag && !shared) {
            n = HORSE_DELTA_SHARED_DST;
            if (n > left || !operand(&p, end, &offset) || offset > size ||
                HORSE_DELTA_SHARED_SRC > size - offset ||
                !decode(src + offset, HORSE_DELTA_SHARED_SRC, out, n,
                        horse_delta_data, horse_delta_data + HORSE_DELTA_SHARED_SIZE, 1)) return 0;
        } else
#else
        (void)shared;
#endif
        if (!n || n > left) return 0;
        else if (tag & 1) {
            if (!operand(&p, end, &offset) || offset > size || n > size - offset) return 0;
            memcpy(out, src + offset, n);
        } else {
            if (n > (size_t)(end - p)) return 0;
            memcpy(out, p, n);
            p += n;
        }
        out += n;
        left -= n;
    }
    return !left;
}

static const HorseDelta *find(const char *name) {
    if (!name) return NULL;
    while (*name == '/') ++name;
    if (*name != 'E' && *name != 'P' && *name != 'R') return NULL;
    for (unsigned i = 0; i < HORSE_DELTA_COUNT; ++i) {
        const char *a = name, *b = horse_deltas[i].path;
        if (*a != *b) continue;
        while (*a && *a == *b) { ++a; ++b; }
        if (!*a && !*b) return horse_deltas + i;
    }
    return NULL;
}

const char *horse_resolve(const char *relative) {
    const HorseDelta *d = find(relative);
    if (!d || d->donor[0] != 'c' || atomic_load(&tables) != BOTH_READY) return NULL;
    return d->donor;
}

static void query_size(QolContext *ctx) {
    const HorseDelta *d = find(*(const char **)(ctx->x[20] + 8));
    if (d && d->src_size == ctx->x[0] && d->dst_size > d->src_size)
        ctx->x[0] = d->dst_size;
}

// main+5f5088 reserves 0x120 bytes. The gap between the ownership
// pointer (+40) and bytes read (+4c) is private to this invocation.
static unsigned *selection(QolContext *ctx) {
    return (unsigned *)(ctx->x[29] - 0x78);
}

static void reserve_size(QolContext *ctx) {
    *selection(ctx) = 0;
    uintptr_t arg = ctx->x[28];
    const HorseDelta *d = find(*(const char **)arg);
    if (!d) return;
    if (d->donor[0] == 'c') *selection(ctx) = REJECT_FLOW;
    if (d->path[0] != 'R' && atomic_load(&tables) != BOTH_READY) return;
    if (d->src_size != ctx->x[25]) return;
    unsigned cap = ctx->x[23];
    if (cap < d->dst_size) {
        unsigned alignment = *(uint32_t *)(arg + 0x2c);
        if (!alignment) alignment = 32;
        if (alignment > 0x100000) return;
        cap = (d->dst_size + alignment - 1) / alignment * alignment;
        if (*(uintptr_t *)(arg + 0x20) && *(uint32_t *)(arg + 0x28) < cap) return;
        ctx->x[23] = cap;
    }
    *selection(ctx) = 1 + (unsigned)(d - horse_deltas);
    trace(d->path);
}

static int apply(const HorseDelta *d, uint8_t *data) {
    if (d->offset > sizeof horse_delta_data || d->length > sizeof horse_delta_data - d->offset ||
        d->dst_size > sizeof buffer || hash(data, d->src_size) != d->src_hash) return 0;
    const uint8_t *p = horse_delta_data + d->offset;
    while (atomic_flag_test_and_set(&busy)) {}
    int ok = decode(data, d->src_size, buffer, d->dst_size, p, p + d->length, 0)
          && hash(buffer, d->dst_size) == d->dst_hash;
    if (ok) memcpy(data, buffer, d->dst_size);
    atomic_flag_clear(&busy);
    return ok;
}

// Match main+5f5758's failure handling. Never publish the original flow
// under a private event name if expansion or validation failed.
static void reject_flow(QolContext *ctx) {
    if (ctx->x[26] && ctx->x[27]) {
        void (*release)(void *) = (void *)0x7000342c40ull;
        release((void *)ctx->x[26]);
    }
    ctx->x[26] = ctx->x[25] = ctx->x[23] = ctx->x[27] = 0;
    trace("Horse Companion rejected private event\n");
}

static void finish_load(QolContext *ctx) {
    unsigned i = *selection(ctx);
    if (i == REJECT_FLOW) {
        reject_flow(ctx);
        return;
    }
    if (!i || i > HORSE_DELTA_COUNT) return;
    const HorseDelta *d = horse_deltas + i - 1;
    if (ctx->x[26] && d->src_size == ctx->x[25] && d->dst_size <= ctx->x[23] &&
        apply(d, (uint8_t *)ctx->x[26])) {
        ctx->x[25] = d->dst_size;
        if (d->path[0] == 'R')
            atomic_fetch_or(&tables, d->path[5] == 'E' ? TABLE_SETTING : TABLE_INFO);
        trace(" Horse Companion applied\n");
    } else if (d->donor[0] == 'c') reject_flow(ctx);
    else trace(" Horse Companion rejected\n");
}

extern void install_virtual_fs(void);
void install_resources(void) {
    install_virtual_fs();
    qol_inline(0x16b140, query_size);
    qol_inline(0x5f5244, reserve_size);
    qol_inline(0x5f5368, finish_load);
}
