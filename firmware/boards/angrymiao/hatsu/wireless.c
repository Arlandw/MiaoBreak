// SPDX-License-Identifier: MIT
// Companion's private BLE transport uses ZMK Studio framing and its existing
// permission checks. No advertising, new bonds or extra radio connection.
#include <zephyr/kernel.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/sys/byteorder.h>
#include <zmk/ble.h>
#include <zmk/endpoints.h>
#include <zmk/events/ble_active_profile_changed.h>
#include <zmk/studio/rpc.h>
#include "msg_framing.h"

int hatsu_wireless_read(uint8_t id, uint8_t *out);
int hatsu_wireless_write(uint8_t id, const uint8_t *p);

#define H_UUID(id) BT_UUID_DECLARE_128(BT_UUID_128_ENCODE(0x74530000 + (id), 0x7e15, 0x49a0, 0x997a, 0x115cacc44182))
#define DENY BT_GATT_ERR(BT_ATT_ERR_AUTHORIZATION)
#define INVALID BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN)
#define WINDOW 240
#define MAX_REQUEST 128
#define MAX_REPLY 4096

static atomic_t enabled;
static struct k_spinlock guard;
static uint8_t request[MAX_REQUEST], reply[MAX_REPLY], staging[MAX_REPLY];
static size_t received, expected, available, window, used;
static bool overflow, awaiting;
static int64_t started;

static bool unlocked(void) {
    return zmk_studio_core_get_lock_state() == ZMK_STUDIO_CORE_LOCK_STATE_UNLOCKED;
}

struct bond_check { const bt_addr_le_t *addr; bool found; };
static void check_bond(const struct bt_bond_info *info, void *arg) {
    struct bond_check *check = arg;
    if (!bt_addr_le_cmp(&info->addr, check->addr)) check->found = true;
}

static bool selected(struct bt_conn *conn) {
    struct zmk_endpoint_instance ep = zmk_endpoint_get_selected();
    if (!atomic_get(&enabled) || ep.transport != ZMK_TRANSPORT_BLE ||
        ep.ble.profile_index != zmk_ble_active_profile_index() ||
        bt_conn_get_security(conn) < BT_SECURITY_L2) return false;
    struct bt_conn *active = zmk_ble_active_profile_conn();
    if (!active) return false;
    bool match = conn == active;
    bt_conn_unref(active);
    if (!match) return false;
    struct bond_check check = {.addr = zmk_ble_active_profile_addr()};
    bt_foreach_bond(BT_ID_DEFAULT, check_bond, &check);
    return check.found;
}

static void reset_session(void) {
    k_spinlock_key_t key = k_spin_lock(&guard);
    received = expected = available = window = 0;
    awaiting = false;
    k_spin_unlock(&guard, key);
}

static int start(void) {
    reset_session();
    atomic_set(&enabled, 1);
    return 0;
}
static int stop(void) {
    atomic_clear(&enabled);
    reset_session();
    return 0;
}

static int profile_event(const zmk_event_t *ev) {
    if (as_zmk_studio_core_lock_state_changed(ev)) {
        if (!unlocked()) reset_session();
        return ZMK_EV_EVENT_BUBBLE;
    }
    if (atomic_get(&enabled)) {
        reset_session();
        zmk_studio_core_lock();
    }
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(hatsu_wireless_profile, profile_event);
ZMK_SUBSCRIPTION(hatsu_wireless_profile, zmk_ble_active_profile_changed);
ZMK_SUBSCRIPTION(hatsu_wireless_profile, zmk_studio_core_lock_state_changed);

static ssize_t read_report(struct bt_conn *conn, const struct bt_gatt_attr *attr,
                           void *buf, uint16_t len, uint16_t offset) {
    uint8_t data[16];
    if (!selected(conn) || hatsu_wireless_read((uintptr_t)attr->user_data, data)) return DENY;
    return bt_gatt_attr_read(conn, attr, buf, len, offset, data, sizeof(data));
}

static ssize_t write_report(struct bt_conn *conn, const struct bt_gatt_attr *attr,
                            const void *buf, uint16_t len, uint16_t offset, uint8_t flags) {
    if (!selected(conn) || !unlocked()) return DENY;
    if (flags || offset || len != 16) return INVALID;
    if (hatsu_wireless_write((uintptr_t)attr->user_data, buf)) return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
    zmk_studio_core_reschedule_lock_timeout();
    return len;
}

// A write contains total length, byte offset, then up to 18 bytes. Zero
// total selects a response window. Never feed an incomplete frame to Studio.
static bool complete_frame(const uint8_t *data, size_t n) {
    if (n < 3 || data[0] != FRAMING_SOF || data[n-1] != FRAMING_EOF) return false;
    for (size_t i = 1; i < n-1; ++i) {
        if (data[i] == FRAMING_ESC) {
            if (++i >= n-1) return false;
        } else if (data[i] == FRAMING_SOF || data[i] == FRAMING_EOF) return false;
    }
    return true;
}

static ssize_t rpc_write(struct bt_conn *conn, const struct bt_gatt_attr *attr,
                         const void *buf, uint16_t len, uint16_t offset, uint8_t flags) {
    const uint8_t *p = buf;
    if (!selected(conn) || !unlocked()) return DENY;
    if (flags || offset || len < 3 || len > 20) return INVALID;
    bool notify = false;
    ssize_t ret = INVALID;
    k_spinlock_key_t key = k_spin_lock(&guard);
    if (!p[0]) {
        size_t pos = sys_get_le16(p+1);
        if (len == 3 && pos < available) {
            window = pos;
            ret = len;
        }
        goto done;
    }
    if (awaiting && k_uptime_get() - started < 10000) goto done;
    if (p[0] > MAX_REQUEST || p[1] + len - 2 > p[0]) goto done;
    if (!p[1]) {
        awaiting = false;
        available = window = received = 0;
        expected = p[0];
    }
    if (p[1] != received || expected != p[0]) goto done;
    memcpy(request + received, p + 2, len - 2);
    received += len - 2;
    if (received == expected) {
        struct ring_buf *rx = zmk_rpc_get_rx_buf();
        if (!complete_frame(request, received) || ring_buf_space_get(rx) < received) goto done;
        awaiting = true;
        started = k_uptime_get();
        ring_buf_put(rx, request, received);
        notify = true;
        received = expected = 0;
    }
    ret = len;
done:
    k_spin_unlock(&guard, key);
    if (notify) zmk_rpc_rx_notify();
    return ret;
}

static ssize_t rpc_read(struct bt_conn *conn, const struct bt_gatt_attr *attr,
                        void *buf, uint16_t len, uint16_t offset) {
    if (!selected(conn) || !unlocked()) return DENY;
    uint8_t page[WINDOW+4];
    k_spinlock_key_t key = k_spin_lock(&guard);
    size_t n = MIN(available-window, WINDOW);
    sys_put_le16(available, page);
    sys_put_le16(window, page+2);
    memcpy(page+4, reply+window, n);
    k_spin_unlock(&guard, key);
    return bt_gatt_attr_read(conn, attr, buf, len, offset, page, n+4);
}

// Studio serializes responses. Always drain its ring, even on disconnect or
// overflow. Asynchronous notifications must not overwrite the current reply.
static void *tx_begin(void) {
    used = 0;
    overflow = false;
    return NULL;
}
static void tx(struct ring_buf *ring, size_t added, bool done, void *ctx) {
    used += ring_buf_get(ring, staging + used, sizeof(staging) - used);
    if (!ring_buf_is_empty(ring)) {
        overflow = true;
        ring_buf_reset(ring);
    }
    if (!done || used < 3 || staging[0] != FRAMING_SOF || staging[1] != 0x0a) return;
    k_spinlock_key_t key = k_spin_lock(&guard);
    if (awaiting && !overflow && unlocked() && atomic_get(&enabled)) {
        memcpy(reply, staging, used);
        available = used;
        window = 0;
    }
    awaiting = false;
    k_spin_unlock(&guard, key);
}

ZMK_RPC_TRANSPORT(hatsu_gatt, ZMK_TRANSPORT_BLE, start, stop, tx_begin, tx);

#define RW (BT_GATT_CHRC_READ | BT_GATT_CHRC_WRITE)
#define ENCRYPT (BT_GATT_PERM_READ_ENCRYPT | BT_GATT_PERM_WRITE_ENCRYPT)
BT_GATT_SERVICE_DEFINE(zz_hatsu_wireless, BT_GATT_PRIMARY_SERVICE(H_UUID(0)),
    BT_GATT_CHARACTERISTIC(H_UUID(1), RW, ENCRYPT, read_report, write_report, (void *)1),
    BT_GATT_CHARACTERISTIC(H_UUID(2), BT_GATT_CHRC_READ, BT_GATT_PERM_READ_ENCRYPT, read_report, NULL, (void *)2),
    BT_GATT_CHARACTERISTIC(H_UUID(4), RW, ENCRYPT, read_report, write_report, (void *)4),
    BT_GATT_CHARACTERISTIC(H_UUID(5), RW, ENCRYPT, rpc_read, rpc_write, NULL));
