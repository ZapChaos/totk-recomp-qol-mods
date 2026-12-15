#include "qol.h"
#include <stdbool.h>

// Game 1.4.3. The map stores the original icon and index throughout.
enum { HORSE = 2, START_POINT = 15, LABO = 16 };
#define PREFIX "TotkCustomizations_HorseTravel"
#define FLOW(name) "content:/Event/EventFlow/" PREFIX name ".bfevfl.zs"
#define SETTING(name) "Work/Event/EventSetting/" name ".engine__event__EventSettingParam.gyml"

extern uint32_t get_entry_type(int *, const char *)
    __asm__("_ZN2nn2fs12GetEntryTypeEPNS0_18DirectoryEntryTypeEPKc");

static bool file_exists(const char *path) {
#ifdef HORSE_RESOURCES
    // The plugin's own SDK import bypasses main's virtual OpenFile/GetEntryType.
    extern const char *horse_resolve(const char *);
    path = horse_resolve(path + sizeof("content:/") - 1);
    if (!path) return false;
#endif
    int type;
    return get_entry_type(&type, path) == 0 && type == 1;
}

static bool available(void) {
    return file_exists(FLOW("Arrive")) && file_exists(FLOW("Depart"));
}

// Both dispatch tables start at Horse. Only borrow the StartPoint case,
// before the game's own unlock and scene checks, then its localized guide.
static void menu_case(QolContext *ctx) {
    if ((uint32_t)ctx->x[8] == 0 && available()) ctx->x[8] = START_POINT - HORSE;
}

static void guide_key(QolContext *ctx) {
    if ((uint32_t)ctx->x[8] == HORSE) ctx->x[8] = START_POINT;
}

// The native selector chooses ordinary warp, closing the pad or leaving
// a sage. Keep its choice, including whether it returned an entire path.
static const struct {
    const char *stock, *name, *stock_path, *path, *flow;
} departures[] = {
#define EVENT(stock, name, flow) {stock, PREFIX name, SETTING(stock), SETTING(PREFIX name), FLOW(flow)}
    EVENT("DmF_SY_WarpIn", "Depart", "Depart"),
    EVENT("DmF_SY_PadEndAndWarp", "PadEnd", "PadEnd"),
#define LEAVE(sage) EVENT("BreakawayWarpFromSage" sage, "Leave" sage, "Breakaway")
    LEAVE("Water"), LEAVE("Wind"), LEAVE("Fire"), LEAVE("Electric"), LEAVE("Soul"),
#undef LEAVE
#undef EVENT
};

static bool rename_departure(uint64_t request) {
    char *name = *(char **)(request + 0x1a90);
    uint32_t capacity = *(uint32_t *)(request + 0x1a98);
    if (!name || !capacity) return false;
    size_t len = 0;
    while (len < capacity && name[len]) ++len;
    if (len == capacity) return false;
    for (size_t i = 0; i < sizeof departures / sizeof departures[0]; ++i) {
        const char *stock = departures[i].stock;
        const char *replacement = departures[i].name;
        if (len != strlen(stock) || memcmp(name, stock, len)) {
            stock = departures[i].stock_path;
            if (len != strlen(stock) || memcmp(name, stock, len)) continue;
            replacement = departures[i].path;
        }
        size_t bytes = strlen(replacement) + 1;
        if (bytes > capacity || !file_exists(departures[i].flow)) return false;
        memcpy(name, replacement, bytes);
        return true;
    }
    return false;
}

typedef struct {
    float position[3];
    bool submitted;
} HorseWarp;

static const float horse_rotation[3];
typedef void (*CoordinateWarp)(uint64_t, const float *, const float *);
static const CoordinateWarp reserve = (CoordinateWarp)0x7001fd1470ull;

// 0x1fd147c saves x28 at +0x10 and restores it at 0x1fd169c. It never
// otherwise uses x28. Carry this invocation's stack-local result through
// the synchronous constructor without a process-wide "next warp" flag.
static void identify_warp(QolContext *ctx) {
    ctx->x[28] = ctx->x[2] == (uintptr_t)horse_rotation ? ctx->x[1] : 0;
}

static void pass_result(QolContext *ctx) {
    ctx->x[2] = ctx->x[28];
}

static uint32_t submit(uint64_t manager, uint64_t request, HorseWarp *horse) {
    uint32_t (*send)(uint64_t, uint64_t) = (void *)0x7000cac4ccull;
    if (horse && !rename_departure(request)) return 0;
    uint32_t result = send(manager, request);
    if (horse) horse->submitted = result & 1;
    return result;
}

// A failed request must still run both destructors, but must not notify the
// scene component about a departure. Its ordinary null branch does that.
static uint64_t departure_component(uint64_t scene, uint32_t index, const HorseWarp *horse) {
    uint64_t (*lookup)(uint64_t, uint32_t) = (void *)0x700089f9b0ull;
    return horse && !horse->submitted ? 0 : lookup(scene, index);
}

static bool confirm(uint64_t sequence) {
    const volatile uint64_t *game_data = (void *)0x7003ad66b0ull;
    uint32_t (*read_slot)(uint64_t, int *, uint32_t) = (void *)0x700061fdd0ull;
    uint32_t (*read_position)(uint64_t, float *, uint32_t) = (void *)0x70008abfd0ull;
    uint64_t manager = *game_data;
    if (!sequence || !manager || !available()) return false;
    int slot = -1, current = -1;
    HorseWarp warp = {0};
    if (!(read_slot(manager, &slot, 0x8843d8d7) & 1) || slot < 0 || slot >= 16 ||
        !(read_position(manager, warp.position, 0x3e8bf898) & 1)) return false;
    const float *p = warp.position;
    if (!__builtin_isfinite(p[0]) || !__builtin_isfinite(p[1]) || !__builtin_isfinite(p[2]) ||
        (p[0] == 0 && p[1] == 0 && p[2] == 0)) return false;
    if (*game_data != manager || !(read_slot(manager, &current, 0x8843d8d7) & 1) ||
        current != slot || *game_data != manager) return false;

    // The native coordinate wrapper clears the fixed StartPos and overwrites
    // the origin, destination and rotation. Restore all four on refusal.
    char *start = *(char **)(sequence + 0x40);
    if (!start) return false;
    char first = *start;
    uint8_t previous[3 * 3 * sizeof(float)];
    memcpy(previous, (void *)(sequence + 0x18), sizeof previous);
    reserve(sequence, warp.position, horse_rotation);
    if (!warp.submitted) {
        *start = first;
        memcpy((void *)(sequence + 0x18), previous, sizeof previous);
    }
    return warp.submitted;
}

// Horse normally falls through to the no-travel cleanup. On acceptance use
// the existing coordinate-warp case for the map's success bookkeeping. It
// only forms these two addresses, so supply a private token and skip its
// second call. Actual lab and warp-marker calls retain their own arguments.
static const uint8_t completed[0xcc];

static void confirm_icon(QolContext *ctx) {
    if ((uint32_t)ctx->x[9] == HORSE && ctx->x[0] && confirm(ctx->x[20])) {
        ctx->x[9] = LABO;
        ctx->x[0] = (uintptr_t)completed;
    }
}

static void map_warp(uint64_t sequence, const float *position, const float *rotation) {
    if ((uintptr_t)position != (uintptr_t)completed + 0xb4) reserve(sequence, position, rotation);
}

void install_travel(void) {
    qol_inline(0x2154c68, menu_case);    // cmp w8, #0x20
    qol_inline(0x215622c, menu_case);    // cmp w8, #0x20
    qol_inline(0x2158008, guide_key);    // cmp w8, #0x22
    qol_inline(0x215b6b8, confirm_icon); // sub w8, w9, #5
    qol_call(0x215bebc, map_warp);
    qol_inline(0x1fd14c0, identify_warp); // ldr w8, [x1, #8]
    qol_inline(0x1fd1644, pass_result);   // ldr x0, [x8]
    qol_call(0x1fd1648, submit);
    qol_inline(0x1fd1658, pass_result);   // ldr x0, [x8]
    qol_call(0x1fd165c, departure_component);
}
