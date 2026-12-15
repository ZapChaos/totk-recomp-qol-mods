// Host fixture for test_resources.py. Use the guest callbacks with a synthetic
// load frame and the original and reference bytes supplied through stdin.
#include <assert.h>
#include <fcntl.h>
#include <io.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "resources.c"
#include "virtual_fs.c"
#define HORSE_RESOURCES
#define get_entry_type map_entry_type
#include "travel/travel.c"
#undef get_entry_type

void qol_inline(uint32_t pc, void (*cb)(QolContext *)) { (void)pc; (void)cb; }
void qol_call(uint32_t pc, const void *cb) { (void)pc; (void)cb; }
void *qol_replace(uint32_t pc, const void *cb) { (void)pc; (void)cb; return NULL; }

// The plugin calls SDK imports directly, bypassing main's file hooks. Only
// original RomFS donors exist when checking the map prompt or departure.
static const char *missing;
uint32_t map_entry_type(int *kind, const char *path) {
    assert(!strstr(path, "TotkCustomizations_"));
    if (missing && strstr(path, missing)) return 0x202;
    *kind = 1;
    return 0;
}

static void check_map(void) {
    if (!find(&FLOW("Arrive")[sizeof("content:/") - 1])) return;
    QolContext ctx = {0};
    atomic_store(&tables, TABLE_INFO);
    menu_case(&ctx);
    assert(!ctx.x[8]);
    atomic_store(&tables, BOTH_READY);
    missing = "DmF_SY_WarpOut.";
    assert(!available());
    missing = "DmF_SY_WarpIn.";
    assert(!available());
    missing = NULL;
    menu_case(&ctx);
    assert(ctx.x[8] == START_POINT - HORSE);
    for (unsigned i = 0; i < sizeof departures / sizeof *departures; ++i)
        assert(file_exists(departures[i].flow));
}

static const char *seen;
static uint32_t mock_type(int *out, const char *path) {
    seen = path;
    *out = 1;
    return 17;
}

static uint32_t mock_open(uint64_t *out, const char *path, int mode) {
    seen = path;
    *out = 0x100000003ull;
    return 20 + mode;
}

static void check_paths(const char *name, const char *donor) {
    char path[160], target[160];
    get_entry_type = mock_type;
    open_file = mock_open;
    snprintf(target, sizeof target, "content:/%s", donor);
    for (int i = 0; i < 2; ++i) {
        snprintf(path, sizeof path, "content:/%s%s", i ? "/" : "", name);
        const char *expected = strcmp(name, donor) ? target : path;
        int kind;
        uint64_t handle;
        assert(flow_type(&kind, path) == 17 && kind == 1 && !strcmp(seen, expected));
        assert(flow_open(&handle, path, 1) == 21 && handle == 0x100000003ull && !strcmp(seen, expected));
        assert(flow_open(&handle, path, 2) == 22 && seen == path);
        strcat(path, ".bak");
        assert(flow_path(path) == path);
    }
    snprintf(path, sizeof path, "save:/%s", name);
    assert(flow_path(path) == path);
    assert(flow_path(target) == target);
    snprintf(path, sizeof path, "content:/Event/EventFlow/../%s", name);
    assert(flow_path(path) == path);
    assert(flow_path(NULL) == NULL && !find(NULL));
}

static void check_malformed(void) {
    static const uint8_t src[] = {1};
    uint8_t out[2] = {0};
    // Zero-length copy, truncated literal, invalid source offsets and ULEB overflow.
    static const uint8_t bad[][5] = {{1}, {2}, {3, 1}, {3, 2}, {0x80}, {0x80, 0x80, 0x80, 0x80, 16}};
    static const size_t sizes[] = {1, 1, 2, 2, 1, 5};
    for (size_t i = 0; i < sizeof sizes / sizeof *sizes; ++i)
        assert(!decode(src, 1, out, 1, bad[i], bad[i] + sizes[i], 0));
    assert(!decode(src, 1, out, 1, src, src, 0));
}

static void check_load(const HorseDelta *d, const uint8_t *source, const uint8_t *expected) {
    struct {
        const char *name;
        uint64_t pad[3];
        uintptr_t external;
        unsigned bytes, alignment;
    } args = {.name = d->path};
    struct { uint64_t unused; const char *name; } query = {0, d->path};
    uint64_t frame[40] = {0};
    QolContext ctx = {0};
    unsigned capacity = (d->dst_size + 31) / 32 * 32;
    unsigned span = (d->src_size > capacity ? d->src_size : capacity) + 32;
    uint8_t *data = malloc(span);
    assert(data);
    memset(data, 0x5a, span);
    memcpy(data, source, d->src_size);
    ctx.x[20] = (uintptr_t)&query;
    ctx.x[28] = (uintptr_t)&args;
    ctx.x[29] = (uintptr_t)&frame[24];
    ctx.x[26] = (uintptr_t)data;
    ctx.x[0] = d->src_size;
    query_size(&ctx);
    assert(ctx.x[0] == (d->src_size > d->dst_size ? d->src_size : d->dst_size));
    ctx.x[0] = d->src_size + 1;
    query_size(&ctx);
    assert(ctx.x[0] == d->src_size + 1);

    ctx.x[23] = d->src_size;
    unsigned private_flow = d->donor[0] == 'c';
    unsigned failed = private_flow ? REJECT_FLOW : 0;
    if (private_flow) {
        atomic_store(&tables, TABLE_SETTING);
        assert(!horse_resolve(d->path));
        ctx.x[25] = d->src_size;
        reserve_size(&ctx);
        assert(*selection(&ctx) == REJECT_FLOW);
        QolContext denied = ctx;
        finish_load(&denied);
        assert(!denied.x[26] && !denied.x[25] && !denied.x[23]);
        atomic_store(&tables, BOTH_READY);
    }
    ctx.x[25] = d->src_size + 1;
    *selection(&ctx) = 1;
    reserve_size(&ctx);
    assert(*selection(&ctx) == failed && ctx.x[23] == d->src_size);
    ctx.x[25] = d->src_size;
    args.name = "Event/EventFlow/TotkCustomizations_HorseUnknown.bfevfl.zs";
    reserve_size(&ctx);
    assert(!*selection(&ctx) && ctx.x[23] == d->src_size);
    args.name = d->path;
    if (d->dst_size > d->src_size) {
        args.alignment = 0x100001;
        reserve_size(&ctx);
        assert(*selection(&ctx) == failed && ctx.x[23] == d->src_size);
        args.alignment = 0;
        args.external = (uintptr_t)data;
        args.bytes = capacity - 1;
        reserve_size(&ctx);
        assert(*selection(&ctx) == failed && ctx.x[23] == d->src_size);
        args.bytes = capacity;
    }
    reserve_size(&ctx);
    assert(*selection(&ctx) == 1 + (unsigned)(d - horse_deltas));
    assert(ctx.x[23] == (d->dst_size > d->src_size ? capacity : d->src_size));
    QolContext valid = ctx;
    ctx.x[25]--;
    finish_load(&ctx);
    assert(ctx.x[25] == (private_flow ? 0 : d->src_size - 1) && !memcmp(data, source, d->src_size));
    ctx = valid;
    ctx.x[23] = d->dst_size - 1;
    finish_load(&ctx);
    assert(ctx.x[25] == (private_flow ? 0 : d->src_size) && !memcmp(data, source, d->src_size));
    ctx = valid;

    data[0] ^= 1;
    finish_load(&ctx);
    assert(ctx.x[25] == (private_flow ? 0 : d->src_size));
    assert(ctx.x[26] == (private_flow ? 0 : (uintptr_t)data));
    ctx = valid;
    data[0] ^= 1;
    assert(!memcmp(data, source, d->src_size));
    HorseDelta bad = *d;
    bad.dst_hash ^= 1;
    assert(!apply(&bad, data) && !memcmp(data, source, d->src_size));
    bad = *d;
    --bad.length;
    assert(!apply(&bad, data) && !memcmp(data, source, d->src_size));
    bad.offset = sizeof horse_delta_data + 1;
    assert(!apply(&bad, data));

    finish_load(&ctx);
    assert(ctx.x[25] == d->dst_size && !memcmp(data, expected, d->dst_size));
    for (unsigned i = d->dst_size; i < span; ++i)
        assert(data[i] == (i < d->src_size ? source[i] : 0x5a));
    free(data);
}

int main(int argc, char **argv) {
    assert(argc == 6 && strtoul(argv[3], NULL, 10) == HORSE_DELTA_COUNT);
    const HorseDelta *d = find(argv[1]);
    assert(d && d->src_size == strtoul(argv[4], NULL, 10) && d->dst_size == strtoul(argv[5], NULL, 10));
    assert(_setmode(_fileno(stdin), _O_BINARY) != -1);
    uint8_t *source = malloc(d->src_size), *expected = malloc(d->dst_size);
    assert(source && expected);
    assert(fread(source, 1, d->src_size, stdin) == d->src_size);
    assert(fread(expected, 1, d->dst_size, stdin) == d->dst_size && fgetc(stdin) == EOF);
    check_map();
    atomic_store(&tables, BOTH_READY);
    check_paths(argv[1], argv[2]);
    if (d->path[0] == 'R') atomic_store(&tables, 0);
    check_malformed();
    check_load(d, source, expected);
    if (d->path[0] == 'R') assert(atomic_load(&tables) == (strstr(d->path, "EventSetting.") ? TABLE_SETTING : TABLE_INFO));
    free(source);
    free(expected);
    return 0;
}
