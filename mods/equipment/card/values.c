#include "values.h"

/* TotK 1.4.3, 277178B7DBA1B6D4. Use the same GameData fields and RSDB
   tables as the native inventory detail at main+0x21762f4..0x2176488. */
#define MAIN_BASE UINT64_C(0x7000000000)
typedef uint32_t (*GetField)(uint64_t data, void *out, uint64_t handle, uint32_t hash);
typedef uint64_t (*FindActor)(uint64_t table, const uint64_t *name);
#define GET_INT     ((GetField)(MAIN_BASE + 0x710a20))
#define GET_STRUCT  ((GetField)(MAIN_BASE + 0x16fac0))
#define GET_ENUM    ((GetField)(MAIN_BASE + 0x980288))
#define GAME_ACTOR  ((FindActor)(MAIN_BASE + 0xae6e04))
#define POUCH_ACTOR ((FindActor)(MAIN_BASE + 0x63307c))

static uint64_t pointer_at(uint64_t address) {
    uint64_t ptr;
    __builtin_memcpy(&ptr, (const void *)address, sizeof ptr);
    return ptr;
}

static int32_t integer_at(uint64_t address) {
    int32_t value;
    __builtin_memcpy(&value, (const void *)address, sizeof value);
    return value;
}

static int32_t durability_bonus(uint64_t data, uint64_t handle) {
    uint64_t modifier[2] = {0};
    uint32_t kind;
    int32_t bonus;
    if (!(GET_STRUCT(data, modifier, handle, 0xecff4f2a) & 1) ||
        !(GET_ENUM(data, &kind, (uint64_t)modifier, 0x746585e5) & 1) ||
        (kind != 0xd5cad39b && kind != 0xb2c943ee) ||
        !(GET_INT(data, &bonus, (uint64_t)modifier, 0x446d8c20) & 1))
        return 0;
    return bonus > 0 ? bonus : 0;
}

int durability_values(int type, uint64_t handle, uint64_t actor, int *remaining, int *maximum) {
    if ((type != 0 && type != 1 && type != 3) || !actor || !*(const char *)actor ||
        !handle || !pointer_at(handle))
        return 0;
    uint64_t data = pointer_at(MAIN_BASE + 0x3ad66b0);
    uint64_t tables = pointer_at(MAIN_BASE + 0x3a6f678);
    uint64_t game_actors = tables ? pointer_at(tables + 8) : 0;
    int32_t current;
    if (!data || !game_actors || !(GET_INT(data, &current, handle, 0x0355c603) & 1) || current < 0)
        return 0;
    uint64_t row = GAME_ACTOR(game_actors, &actor);
    int32_t base = row ? integer_at(row + 0x78) : 0;
    if (base <= 0) return 0;

    int64_t left = current, total = base;
    if (type == 0) {
        int32_t extra, recorded;
        if (!(GET_INT(data, &extra, handle, 0x054dedbe) & 1) ||
            !(GET_INT(data, &recorded, handle, 0xee199c3a) & 1))
            return 0;
        if (extra > 0) left += extra;
        /* A negative record means no fuse pool. Include a depleted pool
           only when the game records that it has been consumed. */
        if (recorded >= 0) {
            uint64_t pouch_actors = pointer_at(tables + 0x60);
            uint64_t pouch = pouch_actors ? POUCH_ACTOR(pouch_actors, &actor) : 0;
            if (!pouch) return 0;
            int32_t capacity = integer_at(pouch + 0x134);
            if (capacity > 0 && (extra > 0 || recorded < capacity)) total += capacity;
        }
    }
    total += durability_bonus(data, handle);
    *maximum = total > INT32_MAX ? INT32_MAX : (int)total;
    *remaining = left > *maximum ? *maximum : (int)left;
    return 1;
}
