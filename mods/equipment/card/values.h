#ifndef EQUIPMENT_CARD_VALUES_H
#define EQUIPMENT_CARD_VALUES_H

#include <stdint.h>

/* handle points to this slot's 16-byte GameData handle, actor to its name.
   Both outputs are valid only on success. Also used by equipment sorting. */
int durability_values(int type, uint64_t handle, uint64_t actor, int *remaining, int *maximum);

#endif
