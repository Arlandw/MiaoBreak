// SPDX-License-Identifier: MIT
#pragma once
#include <stdint.h>
#include <errno.h>

// CW2015 datasheet, MODE (Fig. 7). The low bits are commands, not settings.
// Never replay a quick-start or power-on reset, even on an unexpected read.
#define CW2015_MODE 0x0a
#define CW2015_SLEEP 0xc0

static inline int hatsu_wake_gauge(int (*read_byte)(uint8_t, uint8_t *),
                                   int (*write_byte)(uint8_t, uint8_t)) {
    uint8_t mode;
    int rc = read_byte(CW2015_MODE, &mode);
    if (rc || mode == 0) {
        return rc;
    }
    if (mode != CW2015_SLEEP) {
        return -EAGAIN;
    }
    rc = write_byte(CW2015_MODE, 0);
    if (rc) {
        return rc;
    }
    rc = read_byte(CW2015_MODE, &mode);
    return rc ? rc : (mode == 0 ? 0 : -EIO);
}
