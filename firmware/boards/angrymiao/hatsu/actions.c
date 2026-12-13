// SPDX-License-Identifier: MIT
#include <zephyr/kernel.h>
#include <zephyr/settings/settings.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/crc.h>
#include <zmk/studio/core.h>
#include "actions.h"

#define PROFILE "hatsu_actions"
#define CHUNKS (sizeof(struct actions) / 12)
static struct actions saved = {
    .version = 1, .mt = 200, .lt = 200,
    .macros = {[0 ... 3] = {.wait = 30}},
    .dances = {[0 ... 3] = {.term = 200}},
};
static struct actions draft;
static uint32_t active_crc, saved_crc;
static uint8_t cursor, next;
static atomic_t busy;
static int error;
static uint8_t result;
static uint32_t checksum(const struct actions *p) {
    return crc32_ieee((const uint8_t *)p, sizeof(*p));
}

static int load(const char *key, size_t len, settings_read_cb read_cb, void *arg, void *param) {
    if ((!key || !*key) && len == sizeof(draft) && read_cb(arg, &draft, len) == len &&
        valid_actions(&draft)) saved = draft;
    return 0;
}

static void activate(void) {
    hatsu_macros(&saved);
    hatsu_dances(&saved);
    hatsu_timing(&saved);
    hatsu_combos(&saved);
    active_crc = saved_crc;
}

void hatsu_actions_init(void) {
    error = settings_subsys_init();
    if (!error) error = settings_load_subtree_direct(PROFILE, load, NULL);
    saved_crc = checksum(&saved);
    activate();
}

// Local scan, split events, behavior timers and this work run serially on
// k_sys_work_q. Never reconfigure a gesture between its press and release.
static void persist(struct k_work *work) {
    extern struct k_msgq zmk_behavior_queue_msgq;
    if (zmk_studio_core_get_lock_state() != ZMK_STUDIO_CORE_LOCK_STATE_UNLOCKED) {
        result = 2;
    } else if (!hatsu_timing_idle() || !hatsu_dances_idle() || !hatsu_combos_idle() ||
               k_msgq_num_used_get(&zmk_behavior_queue_msgq)) {
        result = 3;
    } else if (settings_save_one(PROFILE, &draft, sizeof(draft))) {
        result = 2;
    } else {
        saved = draft;
        saved_crc = checksum(&saved);
        activate();
    }
    atomic_clear(&busy);
}
K_WORK_DEFINE(save_actions, persist);

// Report 4. Cursor 0 is status. Data cursors 1..27 each carry 12 bytes.
int actions_get(uint8_t **data, int32_t *len) {
    static uint8_t buf[16];
    memset(buf, 0, sizeof(buf));
    buf[0] = 4;
    buf[1] = 1;
    *data = buf;
    *len = sizeof(buf);
    if (atomic_get(&busy)) {
        buf[3] = 1;
    } else if (cursor) {
        buf[2] = cursor;
        memcpy(buf + 4, (uint8_t *)&saved + (cursor - 1) * 12, 12);
    } else {
        buf[3] = error ? 2 : result;
        sys_put_le32(saved_crc, buf + 4);
        sys_put_le32(active_crc, buf + 8);
    }
    return 0;
}

int actions_set(const uint8_t *p) {
    if (atomic_get(&busy) || p[0] != 4 || p[1] != 1 || p[3] > CHUNKS) return -EINVAL;
    cursor = 0;
    switch (p[2]) {
    case 0: // select for read
        result = 0;
        cursor = p[3];
        return 0;
    case 1: // ordered staging
        if (p[3] == 1) next = 1;
        if (!p[3] || p[3] != next) return -EINVAL;
        memcpy((uint8_t *)&draft + (next - 1) * 12, p + 4, 12);
        next++;
        return 0;
    case 2: // compare-and-swap
        if (error || next != CHUNKS + 1 || sys_get_le32(p + 4) != saved_crc ||
            sys_get_le32(p + 8) != checksum(&draft) || !valid_actions(&draft)) return -EINVAL;
        next = 0;
        result = 0;
        if (!memcmp(&draft, &saved, sizeof(saved))) return 0;
        atomic_set(&busy, 1);
        if (k_work_submit(&save_actions) < 0) {
            atomic_clear(&busy);
            return -EIO;
        }
        return 0;
    default:
        return -EINVAL;
    }
}
