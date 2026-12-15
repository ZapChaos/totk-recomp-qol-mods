// Pouch and quick-select share one dot index per category. Index zero is
// different from never having made a choice: only the former sorts on open.
#include "sort.h"
#include <stdatomic.h>

extern uint32_t mount_sd(const char *) __asm__("_ZN2nn2fs11MountSdCardEPKc");
extern uint32_t read_exact(const char *, void *, size_t)
    __asm__("_ZN2nn2fs14ReadFileAtOnceEPKcPvm");
extern uint32_t create_file(const char *, const void *, size_t)
    __asm__("_ZN2nn2fs24CreateAndWriteFileAtOnceEPKcPKvm");
extern uint32_t open_file(uint64_t *, const char *, int)
    __asm__("_ZN2nn2fs8OpenFileEPNS0_10FileHandleEPKci");
extern uint32_t write_file(uint64_t, int64_t, const void *, size_t, const int32_t *)
    __asm__("_ZN2nn2fs9WriteFileENS0_10FileHandleElPKvmRKNS0_11WriteOptionE");
extern void close_file(uint64_t) __asm__("_ZN2nn2fs9CloseFileENS0_10FileHandleE");
extern uint64_t language_code(void) __asm__("_ZN2nn2oe18GetDesiredLanguageEv");

static const char *const paths[] = {
    "qolsort:/quickbar-sort-weapon.txt", "qolsort:/quickbar-sort-bow.txt", NULL,
    "qolsort:/quickbar-sort-shield.txt"
};
enum { UNREAD = -2, UNSET = -1, OPEN_WRITE = 2, NOT_FOUND = 0x202 };
static int mounted;
static int modes[] = {UNREAD, UNREAD, UNREAD, UNREAD};

int sort_dot_count(int kind) {
    return kind == WEAPON ? 3 : equipment(kind) ? 2 : 1;
}

static int valid_choice(int kind, const char bytes[2]) {
    return bytes[1] == '\n' && bytes[0] >= '0' && bytes[0] < '0' + sort_dot_count(kind);
}

static int stored_mode(int kind) {
    if (!equipment(kind)) return UNSET;
    if (modes[kind] != UNREAD) return modes[kind];
    if (!mounted) mounted = mount_sd("qolsort") == 0;
    char bytes[2];
    int mode = UNSET;
    if (mounted && !read_exact(paths[kind], bytes, sizeof bytes) && valid_choice(kind, bytes))
        mode = bytes[0] - '0';
    return modes[kind] = mode;
}

static int dot_index(int kind) {
    int mode = stored_mode(kind);
    return mode < 0 ? 0 : mode;
}

int sort_has_preference(int kind) {
    return stored_mode(kind) != UNSET;
}

int sort_mode(int kind) {
    int index = dot_index(kind);
    return kind != WEAPON && index == 1 ? REMAINING : index;
}

void sort_cycle(int kind) {
    if (!equipment(kind)) return;
    int mode = (dot_index(kind) + 1) % sort_dot_count(kind);
    modes[kind] = mode; // Keep the new choice for this session even on I/O failure.
    if (!mounted) return;
    const char bytes[] = {(char)('0' + mode), '\n'};
    // The emulated SD root is shared with other mods. Never truncate an unknown file.
    char previous[2];
    uint32_t status = read_exact(paths[kind], previous, sizeof previous);
    if (status == NOT_FOUND) {
        create_file(paths[kind], bytes, sizeof bytes);
    } else if (!status && valid_choice(kind, previous)) {
        uint64_t file;
        if (open_file(&file, paths[kind], OPEN_WRITE)) return;
        const int32_t flush = 1;
        write_file(file, 0, bytes, sizeof bytes, &flush);
        close_file(file);
    }
}

typedef struct {
    const uint16_t *text;
    uint32_t length, padding;
    uint64_t metadata;
} Message;
typedef int (*Lookup)(Message *, const char **, const char **, int);
#define LOOKUP ((Lookup)GAME(0xba42c0))
#define STRENGTH_KEY ((const char *)GAME(0x2beaa27))
#define CATEGORY_KEY ((const char *)GAME(0x2cca214))
#define POUCH_GROUP ((const char *)GAME(0x2cb322b))
static const char remaining_key[] = "QuickDurability";

static int plain(Message *out, const uint16_t *label) {
    // Plain UTF-16 descriptors match the original constructor at main+a9a7bc.
    uint32_t length = 0;
    while (label[length]) ++length;
    *out = (Message){label, length, 0, UINT64_MAX};
    return 1;
}

#define LANG(a, b) ((a) | ((b) << 8))
static const uint16_t *remaining_label(uint64_t code) {
    switch (code & 0xffff) {
    case LANG('z','h'): return (code >> 48 & 255) == 't' ? u"按剩餘耐久排序" : u"按剩余耐久排序";
    case LANG('j','a'): return u"残り耐久値順";
    case LANG('k','o'): return u"남은 내구도순";
    case LANG('f','r'): return u"Par durabilité restante";
    case LANG('e','s'): return u"Por durabilidad restante";
    case LANG('d','e'): return u"Nach Resthaltbarkeit";
    case LANG('i','t'): return u"Per resistenza residua";
    case LANG('n','l'): return u"Op resterende duurzaamheid";
    case LANG('p','t'): return u"Por durabilidade restante";
    case LANG('r','u'): return u"По остаточной прочности";
    default: return u"By remaining durability";
    }
}

static int quick_lookup(Message *out, const char **group, const char **key, int flags) {
    // The animated widget also resolves a copy of the message key.
    if (*key && strlen(*key) == sizeof remaining_key - 1 &&
        !memcmp(*key, remaining_key, sizeof remaining_key))
        return plain(out, remaining_label(language_code()));
    return LOOKUP(out, group, key, flags);
}

static int screen_kind(QolContext *c) {
    switch (U32(c->x[19] + 0x1b8)) {
    case 0: return WEAPON;
    case 1: return SHIELD;
    case 2: return BOW;
    default: return -1;
    }
}

static void set_key(QolContext *c, int kind) {
    // The original STR places x8 in the message-key slot on the caller's stack.
    switch (sort_mode(kind)) {
    case ATTACK: c->x[8] = (uint64_t)STRENGTH_KEY; break;
    case REMAINING: c->x[8] = (uint64_t)remaining_key; break;
    }
}

static void quick_key(QolContext *c) { set_key(c, screen_kind(c)); }
static void quick_count(QolContext *c) { c->x[1] = sort_dot_count(screen_kind(c)); }
static void quick_index(QolContext *c) { c->x[1] = dot_index(screen_kind(c)); }
// The overflow screen stores its equipment kind on the shared controller.
static int overflow_kind(QolContext *c) {
    uint64_t controller = U64(c->x[19] + 0x1a0);
    return controller ? (int32_t)U32(controller + 0x8c) : -1;
}
static void overflow_key(QolContext *c) { set_key(c, overflow_kind(c)); }
static void overflow_count(QolContext *c) { c->x[1] = sort_dot_count(overflow_kind(c)); }
static void overflow_index(QolContext *c) { c->x[1] = dot_index(overflow_kind(c)); }
static void pouch_index(QolContext *c) { c->x[1] = dot_index(page_kind((int32_t)c->x[24])); }
static void notice_args(QolContext *c) { c->x[4] = c->x[24]; }

static int label_mode(int kind) {
    if (!equipment(kind)) return -1;
    int mode = sort_mode(kind);
    return mode == ORIGINAL && kind != WEAPON ? ATTACK : mode;
}

static int pouch_label(Message *out, const char **group, const char **key, int flags,
                       int kind, int footer) {
    int mode = label_mode(kind);
    if (mode < 0) return LOOKUP(out, group, key, flags);
    uint64_t code = language_code();
    if (footer && (code & 0xffff) == LANG('z','h')) {
        // The footer has room for shorter labels beside its button icon.
        int hant = (code >> 48 & 255) == 't';
        if (mode == REMAINING) return plain(out, hant ? u"按剩餘耐久" : u"按剩余耐久");
        if (mode == ATTACK) return plain(out, hant ? u"按強度" : u"按强度");
        return plain(out, hant ? u"按種類" : u"按种类");
    }
    if (mode == REMAINING) return plain(out, remaining_label(code));
    const char *pouch_group = POUCH_GROUP;
    const char *pouch_key = mode == ATTACK ? STRENGTH_KEY : CATEGORY_KEY;
    return LOOKUP(out, &pouch_group, &pouch_key, flags);
}

static int notice_lookup(Message *out, const char **group, const char **key, int flags, int page) {
    return pouch_label(out, group, key, flags, page_kind(page), 0);
}

// PauseMenuOverlay can rebuild its own footer independently of the pouch.
// Only the synchronous guide-slot update on the UI thread supplies our label.
static atomic_int displayed = -1;
static atomic_uint_fast64_t writing;
static int writing_kind;

static void footer_reset(QolContext *c) {
    (void)c;
    atomic_store(&displayed, -1);
}

static int footer_lookup(Message *out, const char **group, const char **key, int flags) {
    uint64_t thread = atomic_load(&writing);
    int kind = thread && thread == ui_thread() ? writing_kind : -1;
    return pouch_label(out, group, key, flags, kind, 1);
}

static void footer_update(QolContext *c) {
    int kind = page_kind((int32_t)c->x[23]);
    int label = label_mode(kind);
    if (label == atomic_load(&displayed)) return;
    uint64_t service = U64(GAME(0x3960158));
    if (!service || !U64(service)) return;
    uint64_t (*lookup)(uint64_t, uint32_t) = (void *)GAME(0x1ff18fc);
    void (*guide)(uint64_t, int, int, int) = (void *)GAME(0x2167868);
    uint64_t overlay = lookup(U64(service), 0xf97ab744);
    if (overlay && U32(overlay + 0x1c0) == 0) {
        writing_kind = kind;
        atomic_store(&writing, ui_thread());
        guide(overlay, 1, 4, 3);
        atomic_store(&writing, 0);
        atomic_store(&displayed, label);
    }
}

void install_sort_labels(void) {
    qol_call(0x2128a98, quick_lookup);
    qol_call(0x2128b58, quick_lookup);
    qol_call(0x2128c48, quick_lookup);
    // Initial bindings and animated changes use distinct native branches.
    qol_inline(0x2182664, quick_key);
    qol_inline(0x218266c, quick_count);
    qol_word(0x2182670, NOP);
    qol_inline(0x2182680, quick_index);
    qol_inline(0x2182ac0, quick_key);
    qol_inline(0x2182ac8, quick_count);
    qol_word(0x2182acc, NOP);
    qol_inline(0x2182adc, quick_index);
    qol_word(0x218312c, 0x52800061); // mov w1, #3
    qol_word(0x2183184, 0x52800041); // mov w1, #2
    qol_word(0x21831dc, 0x52800041);

    // Only the equipment branches reach these initial and animated updates.
    qol_inline(0x2183d5c, overflow_key);
    qol_inline(0x2183d64, overflow_count);
    qol_word(0x2183d68, NOP);
    qol_inline(0x2183d78, overflow_index);
    qol_inline(0x2184310, overflow_key);
    qol_inline(0x2184318, overflow_count);
    qol_word(0x218431c, NOP);
    qol_inline(0x218432c, overflow_index);

    qol_inline(0x216738c, footer_reset);
    qol_inline(0x216fdf0, footer_update);
    qol_call(0x21678d4, footer_lookup);
    // remember_event supplies the count before the original MOV w1, #1.
    qol_word(0x2172cc0, NOP);
    qol_inline(0x2172cc8, pouch_index);
    qol_word(0x2172ccc, NOP);
    qol_word(0x2172dd8, NOP);
    qol_inline(0x2172de0, pouch_index);
    qol_word(0x2172de4, NOP);
    qol_inline(0x2172e10, notice_args);
    qol_call(0x2172e14, notice_lookup);
}
