// SPDX-License-Identifier: MIT
#include <zephyr/kernel.h>
#include <zephyr/bluetooth/conn.h>
#include <zmk/endpoints.h>
#include <zmk/workqueue.h>
#include "receiver.h"
#include "profiles.h"

extern int peripheral_slot_index_for_conn(struct bt_conn *conn);
static struct rx_profiles profiles;
static struct k_spinlock guard;
static uint32_t held[52];
static uint8_t mode, links, drops[2], retries;
static uint8_t intervals[2], latencies[2];
static const struct bt_le_conn_param targets[] = {
    BT_LE_CONN_PARAM_INIT(6, 6, 30, 400),
    BT_LE_CONN_PARAM_INIT(6, 6, 0, 400),
    BT_LE_CONN_PARAM_INIT(24, 24, 9, 400),
};
static void tune(struct k_work *work);
static K_WORK_DELAYABLE_DEFINE(tuning, tune);
static unsigned attempts[2];

void hatsu_rx_retry(void) {
    K_SPINLOCK(&guard) { retries++; }
}

void hatsu_rx_link(int i, bool up) {
    if (i < 0 || i >= 2) return;
    K_SPINLOCK(&guard) {
        if (!up && (links & BIT(i))) drops[i]++;
        WRITE_BIT(links, i, up);
        intervals[i] = latencies[i] = attempts[i] = 0;
    }
    if (up) k_work_reschedule_for_queue(zmk_workqueue_lowprio_work_q(), &tuning, K_SECONDS(2));
}

static void inspect(struct bt_conn *conn, void *unused) {
    struct bt_conn_info info;
    int i = peripheral_slot_index_for_conn(conn);
    if (i < 0 || i >= 2 || bt_conn_get_info(conn, &info) ||
        info.role != BT_CONN_ROLE_CENTRAL || info.state != BT_CONN_STATE_CONNECTED) return;
    const struct bt_le_conn_param *request = NULL;
    K_SPINLOCK(&guard) {
        if (links & BIT(i)) {
            intervals[i] = MIN(info.le.interval, 255);
            latencies[i] = MIN(info.le.latency, 255);
            const struct bt_le_conn_param *target = &targets[mode];
            if (info.le.interval != target->interval_min || info.le.latency != target->latency) {
                if (attempts[i] < 3) {
                    attempts[i]++;
                    request = target;
                }
            }
        }
    }
    if (request) bt_conn_le_param_update(conn, request);
}

static void tune(struct k_work *work) {
    bt_conn_foreach(BT_CONN_TYPE_LE, inspect, NULL);
    bool running;
    K_SPINLOCK(&guard) { running = links != 0; }
    if (running) k_work_schedule_for_queue(zmk_workqueue_lowprio_work_q(), &tuning, K_SECONDS(5));
}

uint32_t hatsu_rx_key(uint32_t pos, uint32_t code, bool pressed) {
    if (pos >= ARRAY_SIZE(held)) return code;
    bool usb = zmk_endpoint_get_selected().transport == ZMK_TRANSPORT_USB;
    K_SPINLOCK(&guard) {
        code = rx_key(&profiles, &held[pos], code, pressed, usb, k_uptime_get());
    }
    return code;
}

void hatsu_rx_report(uint8_t *out) {
    K_SPINLOCK(&guard) {
        memcpy(out, (uint8_t[16]){5,'H','X',1,mode,rx_active(&profiles,k_uptime_get()),
            profiles.approved,links,intervals[0],intervals[1],latencies[0],latencies[1],
            drops[0],drops[1],retries,0}, 16);
    }
}

int hatsu_rx_set(const uint8_t *p, bool unlocked, bool linked) {
    if (memcmp(p, "\x05HX\x01", 4)) return -EINVAL;
    int rc = 0;
    K_SPINLOCK(&guard) {
        bool authorized = unlocked && linked && links == 3;
        if (p[4] != 1) {
            rc = rx_command(&profiles, p, authorized, k_uptime_get());
        } else if (!authorized || p[5] >= ARRAY_SIZE(targets) || memcmp(p+6,(uint8_t[10]){0},10)) {
            rc = -EACCES;
        } else {
            mode = p[5];
            attempts[0] = attempts[1] = 0;
        }
    }
    if (!rc && p[4] == 1)
        k_work_reschedule_for_queue(zmk_workqueue_lowprio_work_q(), &tuning, K_NO_WAIT);
    return rc;
}
