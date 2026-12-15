#include "qol.h"
#include <stdatomic.h>

// AINB emits one private event. Defer the original whistle until the same
// horse is present again and the field has resumed its ordinary updates.
#define U64(p) (*(const uint64_t *)(p))
#define U32(p) (*(const uint32_t *)(p))
#define U8(p) (*(const uint8_t *)(p))
enum { IDLE, PENDING, WATCHING, BUSY };
// 1.4.3 writes 3 -> 4 when releasing the event starter (main+0x75e42c).
// The finished state can persist until another request, including after a
// blocked landing. Only read this field. The game owns the transition to 1.
enum { PERFORMER_IDLE = 0, PERFORMER_FINISHED = 4 };
// A normally responding horse can spend over 150 updates turning before
// reducing the distance. Give it time to start, even on the snowy approach.
enum { SECOND_MIN = 8, SECOND_MAX = 180, STALL = 210, WATCH_LIMIT = 900 };
static atomic_int state;
typedef struct { float x, y, z; } Position;
static struct {
    uint64_t scene, player;
    int slot, ticks, field_ticks, force, distant;
    Position origin;
    float best;
} recall;
static const uint32_t outside = 0x8843d8d7;
static uint64_t (*set_vector)(uint64_t, uint64_t);

static uint64_t scene_now(void) {
    uint64_t module = U64(0x7003add238ull);
    return module ? U64(module + 0x1e8) : 0;
}

static uint64_t player_now(uint64_t scene) {
    if (!scene || U32(scene + 0x50) < 14) return 0;
    uint64_t components = U64(scene + 0x58);
    uint64_t resident = components ? U64(components + 13 * 8) : 0;
    if (!resident) return 0;
    uint32_t count = U32(resident + 0x20);
    uint64_t slots = U64(resident + 0x28);
    if (!slots || count > 64) return 0;
    for (uint32_t i = 0; i < count; ++i) {
        uint64_t entry = U64(slots + i * 0x70 + 8);
        uint64_t actor = entry ? U64(entry + 0x40) : 0;
        const char *name = actor ? (const char *)U64(actor + 0x218) : NULL;
        if (name && !memcmp(name, "Player", 7)) return actor;
    }
    return 0;
}

static int slot_now(void) {
    uint64_t storage = U64(0x700395dff0ull);
    uint64_t manager = storage ? U64(storage) : 0;
    int slot = -1;
    int (*read)(uint64_t, int *, uint32_t) = (void *)0x700061fdd0ull;
    return manager && read(manager, &slot, outside) && slot >= 0 && slot < 16 ? slot : -1;
}

static void trace(const char *s) {
    register size_t n __asm__("x1") = strlen(s);
    register uintptr_t p __asm__("x0") = (uintptr_t)s;
    __asm__ volatile("svc 0x27" : "+r"(p), "+r"(n) :: "memory");
}

static float distance(Position a, Position b) {
    float x = a.x - b.x, y = a.y - b.y, z = a.z - b.z;
    return __builtin_sqrtf(x*x + y*y + z*z);
}

static int horse_position(Position *p) {
    uint64_t storage = U64(0x700395dff0ull);
    uint64_t manager = storage ? U64(storage) : 0;
    int (*read)(uint64_t, Position *, uint32_t) = (void *)0x70008abfd0ull;
    return manager && (read(manager, p, 0x3e8bf898) & 1) &&
        __builtin_isfinite(p->x) && __builtin_isfinite(p->y) && __builtin_isfinite(p->z) &&
        (p->x != 0 || p->y != 0 || p->z != 0);
}

// 1.4.3 field camera, same view matrix and clip planes as QueryActorIsInScreen.
// Include the horse's body and allow for some movement since the position update.
static int offscreen(Position horse) {
    uint64_t holder = U64(0x700395e090ull);
    uint64_t camera = holder ? U64(holder) : 0;
    if (!camera) return 0;
    const float *view = (const float *)(camera + 0x43e0);
    const float *planes = (const float *)(camera + 0x42e0);
    const float *depth = (const float *)(camera + 0x44a0);
    const float radius = 4.f;
    float xyz[3];
    for (int i = 0; i < 3; ++i) {
        xyz[i] = view[i]*horse.x + view[4+i]*(horse.y+1.5f) + view[8+i]*horse.z + view[12+i];
        if (!__builtin_isfinite(xyz[i])) return 0;
    }
    if (!(__builtin_isfinite(depth[0]) && __builtin_isfinite(depth[1]) &&
          depth[0] >= 0.f && depth[1] > depth[0])) return 0;
    int hidden = -xyz[2] < depth[0]-radius || -xyz[2] > depth[1]+radius;
    for (int i = 0; i < 4; ++i) {
        const float *p = planes + i*4;
        float margin = p[0]*xyz[0] + p[1]*xyz[1] + p[2]*xyz[2] - p[3];
        if (!__builtin_isfinite(margin)) return 0;
        hidden |= margin > radius;
    }
    return hidden;
}

static uint64_t marker(uint64_t node, uint64_t key) {
    static const char signal[] = "TotkCustomizations_CallReadyOwnedHorse";
    static const char rescue[] = "TotkCustomizations_RescueOwnedHorse";
    static const char far[] = "TotkCustomizations_RecallDistantHorse";
    int distant = (uint32_t)key == 0x51f634c2u;
    int watch = distant || (uint32_t)key == 0x20d950f7u;
    if (!watch && (uint32_t)key != 0x08cd7779u) return set_vector(node, key);
    // The tagged pointer addresses a string reference, not the text itself.
    uint64_t ref = U64(node + 0x30) & ~3ull;
    const char *name = ref ? (const char *)U64(ref) : NULL;
    if (!name || (distant ? memcmp(name, far, sizeof far) :
                  watch ? memcmp(name, rescue, sizeof rescue) : memcmp(name, signal, sizeof signal)))
        return set_vector(node, key);
    int old = atomic_load(&state);
    if ((old != IDLE && old != WATCHING) || !atomic_compare_exchange_strong(&state, &old, BUSY))
        return node;
    uint64_t scene = scene_now(), player = player_now(scene);
    int slot = slot_now();
    int same = old == WATCHING && scene == recall.scene && player == recall.player && slot == recall.slot;
    if (watch && same && recall.ticks < SECOND_MIN) {
        atomic_store(&state, WATCHING);
        return node;
    }
    recall.force = watch && same && recall.ticks <= SECOND_MAX;
    recall.distant = distant;
    recall.scene = scene;
    recall.player = player;
    recall.slot = slot;
    recall.ticks = recall.field_ticks = 0;
    int next = IDLE;
    if (player && slot >= 0) {
        if (!watch) {
            trace("[horse] approach pending");
            next = PENDING;
        } else {
            Position horse;
            recall.origin = *(const Position *)(player + 0x2b4);
            if (horse_position(&horse) && (recall.best = distance(horse, recall.origin)) > 4.f) {
                trace(recall.force ? "[horse] second whistle" : "[horse] watching approach");
                next = WATCHING;
            }
        }
    }
    atomic_store(&state, next);
    return node;
}

// Issue a single ordinary event with Player as starter. The event itself
// rechecks the rider, harness, navigation, physics and camera at execution.
static int watch_tick(uint64_t manager) {
    uint64_t event = U64(0x7003ada558ull);
    if (!event || U64(event + 0x58) || (U32(event + 0xa8) & 0x4809u)) {
        trace("[horse] event unavailable");
        return IDLE;
    }
    if (++recall.ticks > WATCH_LIMIT) return IDLE;
    if (!recall.force && !(recall.distant && recall.ticks == 1) && recall.ticks % 5) return WATCHING;
    Position player = *(const Position *)(recall.player + 0x2b4), horse;
    if (!horse_position(&horse) || !(distance(player, horse) > 4.f)) {
        trace("[horse] watch ended");
        return IDLE;
    }
    if (!recall.force) {
        // Expire the watch if Link leaves the original patch of ground.
        float dy = player.y - recall.origin.y;
        if (!(distance(player, recall.origin) < 4.f && dy > -1.25f && dy < 1.25f)) return IDLE;
        float remaining = distance(horse, recall.origin);
        if (remaining + 1.f < recall.best) {
            recall.best = remaining;
            recall.field_ticks = recall.ticks;
        }
        if (recall.distant && remaining <= 50.f) recall.distant = 0;
        int hidden = recall.distant && (U32(manager + 0x108) != (uint32_t)recall.slot || offscreen(horse));
        if (recall.distant && !hidden && recall.ticks == 1) trace("[horse] visible approach");
        if (!hidden && recall.ticks - recall.field_ticks < STALL) return WATCHING;
    }
    uint64_t components = U64(recall.player + 0x228);
    uint64_t performer = components ? U64(components + 0x88) : 0;
    if (!performer || U64(performer + 0x10) != recall.player) {
        trace("[horse] player performer unavailable");
        return IDLE;
    }
    uint32_t status = U32(performer + 0x24);
    if (status != PERFORMER_IDLE && status != PERFORMER_FINISHED) {
        trace("[horse] player performer busy");
        return IDLE;
    }
    if (status == PERFORMER_FINISHED) trace("[horse] retry after event");
    const char *name = "TotkCustomizations_HorseWhistle";
    int (*request)(uint64_t, const char **) = (void *)0x7002b231ccull;
    trace((request(performer, &name) & 1) ? "[horse] rescue requested" : "[horse] rescue declined");
    return IDLE;
}

static void tick(QolContext *ctx) {
    int pending = atomic_load_explicit(&state, memory_order_relaxed);
    if (pending != PENDING && pending != WATCHING) return;
    uint64_t manager = ctx->x[0];
    if (U32(manager + 0x410) != outside) return;
    if (!atomic_compare_exchange_strong(&state, &pending, BUSY)) return;
    uint64_t scene = scene_now();
    int next = IDLE;
    if (scene == recall.scene && player_now(scene) == recall.player && slot_now() == recall.slot &&
        U8(manager + 0x58)) {
        if (pending == WATCHING) {
            atomic_store(&state, watch_tick(manager));
            return;
        }
        if (++recall.ticks > 120) {
            trace("[horse] approach timed out");
            atomic_store(&state, IDLE);
            return;
        }
        next = PENDING;
        uint64_t event = U64(0x7003ada558ull);
        if (!event || U64(event + 0x58) || (U32(event + 0xa8) & (1u << 14))) {
            recall.field_ticks = 0;
        } else if (++recall.field_ticks >= 3 && U32(manager + 0x108) == (uint32_t)recall.slot) {
            int (*whistle)(uint64_t, uint64_t, float) = (void *)0x7001fc04c0ull;
            if (whistle(manager, recall.player, 500.0f)) {
                trace("[horse] approach accepted");
                next = IDLE;
            }
        }
    } else trace("[horse] scene or horse changed");
    atomic_store(&state, next);
}

void install_whistle(void) {
    // The horse's whistle receiver sets its reaction timer to horizontal
    // distance / 11 + 25. Keep the distance term and the normal movement AI.
    if (U32(0x7000cc4230ull) != 0x1e212800u) __builtin_trap();
    qol_word(0xcc4230, 0xd503201f); // nop: fadd s0, s0, s1
    set_vector = qol_replace(0x25880a8, marker);
    qol_inline(0x16e394, tick);
}
