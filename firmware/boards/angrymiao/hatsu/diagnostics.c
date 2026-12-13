// SPDX-License-Identifier: MIT
// On-demand snapshots only. No I2C transactions in USB or Bluetooth callbacks.
#include <zephyr/kernel.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/conn.h>
#include <zmk/workqueue.h>
#include "diagnostics.h"

BUILD_ASSERT(sizeof(struct hatsu_sample) == 6);
#define DIAG_UUID(n) BT_UUID_DECLARE_128(BT_UUID_128_ENCODE(0xb968a201, 0x73bd, 0x4186, 0x940c, n))
#define READ_UUID DIAG_UUID(0xb611acdd0101)

#ifdef HATSU_RADIO
#include <zephyr/sys/byteorder.h>
BUILD_ASSERT(!IS_ENABLED(CONFIG_BT_CTLR_ASSERT_OVERHEAD_START));
#define RADIO_UUID DIAG_UUID(0xb611acdd0102)
// Pinned Nordic LLL ABI. Observe the controller's own late-event decision.
// Do not log, allocate or submit work in the high priority radio path.
struct ull_hdr;
extern uint32_t __real_lll_preempt_calc(struct ull_hdr *, uint8_t, uint32_t);
static atomic_t late;
uint32_t __wrap_lll_preempt_calc(struct ull_hdr *ull, uint8_t id, uint32_t ticks) {
    uint32_t overhead = __real_lll_preempt_calc(ull, id, ticks);
    if (overhead) {
        atomic_inc(&late);
    }
    return overhead;
}

static void radio_sample(uint8_t *out) {
    sys_put_le32(k_uptime_get() / 1000, out);
    sys_put_le16(MIN((uint32_t)atomic_get(&late), UINT16_MAX), out + 4);
}
#endif

struct cache {
    struct hatsu_sample value;
    int64_t stamp;
};
static struct cache local;
static struct k_spinlock guard;

static void update(struct cache *cache, const struct hatsu_sample *value) {
    k_spinlock_key_t key = k_spin_lock(&guard);
    cache->value = *value;
    cache->stamp = k_uptime_get();
    k_spin_unlock(&guard, key);
}

static struct hatsu_sample snapshot(struct cache *cache) {
    k_spinlock_key_t key = k_spin_lock(&guard);
    struct cache copy = *cache;
    k_spin_unlock(&guard, key);
    if (k_uptime_get() - copy.stamp > 8500 && copy.value.flags) {
        return (struct hatsu_sample){.flags = SAMPLE_STALE};
    }
    return copy.value;
}

static void sample(struct k_work *work);
static K_WORK_DEFINE(request, sample);
static void request_sample(void) {
    k_work_submit_to_queue(zmk_workqueue_lowprio_work_q(), &request);
}

#if IS_ENABLED(CONFIG_ZMK_SPLIT_ROLE_CENTRAL)
#include "companion.h"
static struct cache remote;
static const struct bt_uuid *const read_uuid = READ_UUID;
static struct bt_gatt_read_params params;
static atomic_t busy;
#ifdef HATSU_RADIO
static const struct bt_uuid *const radio_uuid = RADIO_UUID;
static uint8_t peer_radio[6];
static int64_t peer_stamp;
static bool peer_valid;
static uint8_t radio_received(struct bt_conn *conn, uint8_t err, struct bt_gatt_read_params *p,
                              const void *data, uint16_t len) {
    k_spinlock_key_t key = k_spin_lock(&guard);
    peer_valid = !err && data && len == sizeof(peer_radio);
    if (peer_valid) {
        memcpy(peer_radio, data, len);
        peer_stamp = k_uptime_get();
    }
    k_spin_unlock(&guard, key);
    atomic_clear(&busy);
    return BT_GATT_ITER_STOP;
}
#endif

static uint8_t received(struct bt_conn *conn, uint8_t err, struct bt_gatt_read_params *p,
                        const void *data, uint16_t len) {
    struct hatsu_sample result = {0};
    if (!err && data && len == sizeof(result)) {
        memcpy(&result, data, len);
    }
    update(&remote, &result);
    atomic_clear(&busy);
    return BT_GATT_ITER_STOP;
}

static void query(struct bt_conn *conn, void *radio_work) {
    struct bt_conn_info info;
    if (bt_conn_get_info(conn, &info) || info.role != BT_CONN_ROLE_CENTRAL ||
        info.state != BT_CONN_STATE_CONNECTED || bt_conn_get_security(conn) < BT_SECURITY_L2 ||
        !atomic_cas(&busy, 0, 1)) {
        return;
    }
    params = (struct bt_gatt_read_params){
        .func = received,
        .by_uuid = {.start_handle = 1, .end_handle = 0xffff, .uuid = read_uuid},
    };
#ifdef HATSU_RADIO
    if (radio_work) {
        params.func = radio_received;
        params.by_uuid.uuid = radio_uuid;
    }
#endif
    if (bt_gatt_read(conn, &params)) {
        atomic_clear(&busy);
    }
}

#ifdef HATSU_RADIO
static void poll_radio(struct k_work *work) {
    static int64_t next;
    int64_t now = k_uptime_get();
    if (now >= next && (hatsu_status_word() & BIT(31))) {
        next = now + 1000;
        bt_conn_foreach(BT_CONN_TYPE_LE, query, work);
    }
}
static K_WORK_DEFINE(radio_request, poll_radio);

void hatsu_radio_report(uint8_t *out) {
    radio_sample(out);
    bool linked = hatsu_status_word() & BIT(31);
    k_spinlock_key_t key = k_spin_lock(&guard);
    if (!linked) {
        peer_valid = false;
    }
    if (peer_valid && k_uptime_get() - peer_stamp < 3500) {
        memcpy(out + 6, peer_radio, 6);
    } else {
        memset(out + 6, 0xff, 6);
    }
    k_spin_unlock(&guard, key);
    if (linked) {
        k_work_submit_to_queue(zmk_workqueue_lowprio_work_q(), &radio_request);
    }
}
#endif

void hatsu_diagnostics(uint8_t *out) {
    struct hatsu_sample pair[2] = {snapshot(&local)};
    if (hatsu_status_word() & BIT(31)) {
        pair[1] = snapshot(&remote);
    } else {
        update(&remote, &pair[1]);
    }
    memcpy(out, pair, sizeof(pair));
    request_sample();
}
#else
static ssize_t read_battery(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
                            uint16_t len, uint16_t offset) {
    struct hatsu_sample result = snapshot(&local);
    request_sample();
    return bt_gatt_attr_read(conn, attr, buf, len, offset, &result, sizeof(result));
}

#ifdef HATSU_RADIO
static ssize_t read_radio(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
                          uint16_t len, uint16_t offset) {
    uint8_t data[6];
    radio_sample(data);
    return bt_gatt_attr_read(conn, attr, buf, len, offset, data, sizeof(data));
}
#endif
BT_GATT_SERVICE_DEFINE(zz_hatsu_diagnostics,
    BT_GATT_PRIMARY_SERVICE(DIAG_UUID(0xb611acdd0100)),
    BT_GATT_CHARACTERISTIC(READ_UUID, BT_GATT_CHRC_READ, BT_GATT_PERM_READ_ENCRYPT,
                           read_battery, NULL, NULL)
#ifdef HATSU_RADIO
    , BT_GATT_CHARACTERISTIC(RADIO_UUID, BT_GATT_CHRC_READ, BT_GATT_PERM_READ_ENCRYPT,
                             read_radio, NULL, NULL)
#endif
    );
#endif

static void sample(struct k_work *work) {
    static int64_t next;
    int64_t now = k_uptime_get();
    if (now < next) {
        return;
    }
    next = now + 2000;
    struct hatsu_sample value;
    hatsu_measure(&value);
    update(&local, &value);
#if IS_ENABLED(CONFIG_ZMK_SPLIT_ROLE_CENTRAL)
    if (hatsu_status_word() & BIT(31)) {
        bt_conn_foreach(BT_CONN_TYPE_LE, query, NULL);
    }
#endif
}
