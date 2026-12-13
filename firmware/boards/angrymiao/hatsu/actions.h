// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <stdbool.h>

struct sequence { uint16_t wait, count; uint32_t keys[12]; };
struct dance { uint16_t term, count; uint32_t keys[3]; };
struct chord { uint8_t a, b, layer, timeout; uint32_t key; };
struct actions {
    uint32_t version;
    uint16_t mt, lt;
    uint32_t reserved;
    struct sequence macros[4];
    struct dance dances[4];
    struct chord combos[5];
};
_Static_assert(sizeof(struct actions) == 324, "Hatsu profile ABI");

static inline bool valid_action(uint32_t key) {
    uint32_t usage = key & 0xffffff;
    return (usage >= 0x70004 && usage <= 0x70052) || usage == 0x70065 ||
        usage == 0x70076 || key == 0xc00b5 || key == 0xc00b6 || key == 0xc00cd ||
        key == 0xc00e2 || key == 0xc00e9 || key == 0xc00ea;
}
static inline bool valid_actions(const struct actions *p) {
    if (p->version != 1 || p->reserved || p->mt < 75 || p->mt > 600 ||
        p->lt < 75 || p->lt > 600) return false;
    for (int i = 0; i < 4; i++) {
        const struct sequence *m = &p->macros[i];
        const struct dance *d = &p->dances[i];
        if (m->wait < 5 || m->wait > 250 || m->count > 12 ||
            d->term < 100 || d->term > 600 || d->count == 1 || d->count > 3) return false;
        for (int j = 0; j < 12; j++)
            if (j < m->count ? !valid_action(m->keys[j]) : m->keys[j] != 0) return false;
        for (int j = 0; j < 3; j++)
            if (j < d->count ? !valid_action(d->keys[j]) : d->keys[j] != 0) return false;
    }
    for (int i = 0; i < 5; i++) {
        const struct chord *c = &p->combos[i];
        if (!c->key && !c->a && !c->b && !c->layer && !c->timeout) continue;
        if (!valid_action(c->key) || c->a >= c->b || c->b >= 51 ||
            c->a == 48 || c->b == 48 || c->layer > 1 ||
            c->timeout < 15 || c->timeout > 100) return false;
        for (int j = 0; j < i; j++) {
            const struct chord *other = &p->combos[j];
            if (c->a == other->a && c->b == other->b && c->layer == other->layer) return false;
        }
    }
    return true;
}

void hatsu_actions_init(void);
bool hatsu_timing_idle(void);
bool hatsu_dances_idle(void);
bool hatsu_combos_idle(void);
void hatsu_combos(const struct actions *);
void hatsu_macros(const struct actions *);
void hatsu_dances(const struct actions *);
void hatsu_timing(const struct actions *);
int actions_get(uint8_t **data, int32_t *len);
int actions_set(const uint8_t *data);
