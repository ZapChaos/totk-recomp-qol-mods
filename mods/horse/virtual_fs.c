#include "qol.h"

// The generated table resolves only the private flows enabled in this build.
extern const char *horse_resolve(const char *relative);
static uint32_t (*get_entry_type)(int *, const char *);
static uint32_t (*open_file)(uint64_t *, const char *, int);

static const char *flow_path(const char *path) {
    static const char mount[] = "content:/";
    static const char prefix[] = "Event/EventFlow/TotkCustomizations_Horse";
    if (!path) return path;
    const char *relative = path;
    for (size_t i = 0; i < sizeof mount - 1; ++i)
        if (*relative++ != mount[i]) return path;
    while (*relative == '/') ++relative;
    for (size_t i = 0; i < sizeof prefix - 1; ++i)
        if (relative[i] != prefix[i]) return path;
    const char *donor = horse_resolve(relative);
    return donor ? donor : path;
}

static uint32_t flow_type(int *out, const char *path) {
    return get_entry_type(out, flow_path(path));
}

static uint32_t flow_open(uint64_t *out, const char *path, int mode) {
    return open_file(out, mode == 1 ? flow_path(path) : path, mode);
}

void install_virtual_fs(void) {
    // 1.4.3 main PLT entries. Keep the original SDK handle and all subsequent
    // I/O, including short reads and close, on the ordinary RomFS path.
    get_entry_type = qol_replace(0x2bb7f60, flow_type);
    open_file = qol_replace(0x2bb7f80, flow_open);
}
