// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <errno.h>

struct rx_profiles {
    uint8_t maps[4][10], approved, active;
    int64_t until;
};

static inline uint8_t rx_active(const struct rx_profiles *s, int64_t now) {
    return now < s->until ? s->active : 0;
}

static inline int rx_command(struct rx_profiles *s, const uint8_t *p, bool authorized, int64_t now) {
    uint8_t op = p[4], slot = p[5];
    if (slot > 4 || (op != 2 && memcmp(p + 6, (uint8_t[10]){0}, 10))) return -EINVAL;
    if (op == 4 && !slot) {
        memset(s, 0, sizeof(*s));
        return 0;
    }
    if (op == 3) {
        if (slot && !(s->approved & (1u << (slot - 1)))) return -EACCES;
        s->active = slot;
        s->until = now + 3000;
        return 0;
    }
    if (op != 2 || !slot || !authorized) return -EACCES;
    for (int i = 6; i < 16; i += 2) {
        if (!p[i] && !p[i+1]) continue;
        if (p[i] < 4 || p[i] > 82 || p[i+1] < 4 || p[i+1] > 82) return -EINVAL;
        for (int j = 6; j < i; j += 2) if (p[j] == p[i]) return -EINVAL;
    }
    memcpy(s->maps[slot - 1], p + 6, 10);
    s->approved |= 1u << (slot - 1);
    return 0;
}

// Preserve the usage chosen at press time across app changes and expiry.
static inline uint32_t rx_key(const struct rx_profiles *s, uint32_t *held, uint32_t code,
                              bool pressed, bool usb, int64_t now) {
    if (!pressed) {
        uint32_t prior = *held;
        *held = 0;
        return prior ? prior : code;
    }
    uint8_t active = rx_active(s, now);
    if (usb && active && code >= 0x70004 && code <= 0x70052) {
        const uint8_t *map = s->maps[active - 1];
        for (int i = 0; i < 10; i += 2) {
            if (map[i] == (uint8_t)code) {
                code = 0x70000 | map[i+1];
                break;
            }
        }
    }
    return *held = code;
}
