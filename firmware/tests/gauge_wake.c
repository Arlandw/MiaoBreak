// SPDX-License-Identifier: MIT
#include <assert.h>
#include "gauge_wake.h"

static int initial, after, write_result, reads, writes;

static int read_byte(uint8_t reg, uint8_t *value) {
    assert(reg == 0x0a);
    int sample = reads++ ? after : initial;
    if (sample < 0) {
        return sample;
    }
    *value = sample;
    return 0;
}

static int write_byte(uint8_t reg, uint8_t value) {
    assert(reads == 1 && !writes && initial == 0xc0);
    assert(reg == 0x0a && value == 0);
    writes++;
    return write_result;
}

static void check(int start, int wr, int end, int result, int nr, int nw) {
    initial = start;
    after = end;
    write_result = wr;
    reads = writes = 0;
    assert(hatsu_wake_gauge(read_byte, write_byte) == result);
    assert(reads == nr && writes == nw);
}

int main(void) {
    for (int mode = 0; mode < 256; ++mode) {
        if (mode == 0xc0) {
            check(mode, 0, 0, 0, 2, 1);
        } else {
            check(mode, 0, 0, mode ? -EAGAIN : 0, 1, 0);
        }
    }
    check(-ENODEV, 0, 0, -ENODEV, 1, 0);
    check(0xc0, -EIO, 0, -EIO, 1, 1);
    check(0xc0, 0, -ETIMEDOUT, -ETIMEDOUT, 2, 1);
    check(0xc0, 0, 0xc0, -EIO, 2, 1);
    check(0xc0, 0, 0x0f, -EIO, 2, 1);
    return 0;
}
