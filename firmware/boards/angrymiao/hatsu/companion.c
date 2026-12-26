// SPDX-License-Identifier: MIT
// Vendor feature reports only. USB HID_0 remains ZMK's normal keyboard.
#include <zephyr/init.h>
#include <zephyr/usb/usb_device.h>
#include <zephyr/usb/class/usb_hid.h>
#include <zephyr/sys/byteorder.h>
#include <zmk/battery.h>
#include <zmk/studio/core.h>
#include <zmk/events/battery_state_changed.h>
#include "companion.h"
#ifdef HATSU_SLOT_STATUS
#include "receiver.h"
#endif
#ifdef HATSU_WIRELESS
#include <zmk/endpoints.h>
#endif
#ifdef HATSU_ACTIONS
#include "actions.h"
#endif
#ifdef HATSU_DIAGNOSTICS
#include "diagnostics.h"
#endif

BUILD_ASSERT(CONFIG_USB_HID_DEVICE_COUNT == 2);
static const uint8_t descriptor[] = {
    0x06, 0x53, 0xff, 0x09, 0x01, 0xa1, 0x01, // FF53:01 application
    0x85, 0x01, 0x09, 0x02, 0x15, 0x00, 0x26, 0xff, 0x00,
    0x75, 0x08, 0x95, 0x0f, 0xb1, 0x02,
#ifdef HATSU_SLOT_STATUS
    0x85, 0x05, 0x09, 0x06, 0x95, 0x0f, 0xb1, 0x02,
#endif
#ifdef HATSU_DIAGNOSTICS
    0x85, 0x02, 0x09, 0x03, 0x95, 0x0f, 0xb1, 0x02,
#ifdef HATSU_RADIO
    0x85, 0x03, 0x09, 0x04, 0x95, 0x0f, 0xb1, 0x02,
#endif
#endif
#ifdef HATSU_ACTIONS
    0x85, 0x04, 0x09, 0x05, 0x95, 0x0f, 0xb1, 0x02,
#endif
    0xc0,
};

#ifdef HATSU_SLOT_STATUS
#include "receiver_battery.h"
static atomic_t slots[2] = {ATOMIC_INIT(HATSU_OFFLINE), ATOMIC_INIT(HATSU_OFFLINE)};
void hatsu_slot_update(int slot, int level) {
    if (slot >= 0 && slot < 2) {
        if (level == HATSU_OFFLINE || level == HATSU_WAITING)
            hatsu_rx_link(slot, level != HATSU_OFFLINE);
        atomic_set(&slots[slot], level);
    }
}
#else
static atomic_t remote_level = ATOMIC_INIT(255);
#ifdef CONFIG_SHIELD_HATSU_RECEIVER
static atomic_t second_level = ATOMIC_INIT(255);
#endif
static int battery_event(const zmk_event_t *ev) {
    const struct zmk_peripheral_battery_state_changed *b =
        as_zmk_peripheral_battery_state_changed(ev);
    if (b && b->source == 0) {
        atomic_set(&remote_level, b->state_of_charge);
    }
#ifdef CONFIG_SHIELD_HATSU_RECEIVER
    if (b && b->source == 1) {
        atomic_set(&second_level, b->state_of_charge);
    }
#endif
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(hatsu_remote_battery, battery_event);
ZMK_SUBSCRIPTION(hatsu_remote_battery, zmk_peripheral_battery_state_changed);
#endif

static bool unlocked(void) {
    return zmk_studio_core_get_lock_state() == ZMK_STUDIO_CORE_LOCK_STATE_UNLOCKED;
}

static void status_report(uint8_t *reply) {
    memcpy(reply, "\x01HS\x01", 4);
    uint32_t status = hatsu_status_word();
    sys_put_le32(hatsu_preferences(), reply + 4);
    reply[8] = hatsu_sleep_choice();
#ifdef HATSU_SLOT_STATUS
    if (!hatsu_slot_report(reply + 9, atomic_get(&slots[0]), atomic_get(&slots[1]))) {
        status &= ~BIT(31);
    }
#elif defined(CONFIG_SHIELD_HATSU_RECEIVER)
    reply[9] = status & BIT(31) ? atomic_get(&remote_level) : 255;
    reply[10] = status & BIT(31) ? atomic_get(&second_level) : 255;
#else
    reply[9] = hatsu_gauge_valid() ? zmk_battery_state_of_charge() : 255;
    reply[10] = status & BIT(31) ? atomic_get(&remote_level) : 255;
#endif
    reply[11] = (unlocked() ? 1 : 0) | (status & BIT(31) ? 2 : 0);
#ifdef HATSU_SLOT_STATUS
    reply[11] |= BIT(5);
#endif
#ifdef HATSU_ACTIONS
    reply[11] |= BIT(3);
#endif
#ifdef HATSU_DIAGNOSTICS
    reply[11] |= BIT(2);
#endif
#ifdef HATSU_WIRELESS
    reply[11] |= BIT(4);
#endif
    reply[12] = BAR_HOST(status);
    reply[13] = BAR_LAYER(status);
    reply[14] = 1;
    reply[15] = 1; // Report ABI, independent of firmware version.
}

static int report(const struct device *dev, struct usb_setup_packet *setup, int32_t *len,
                  uint8_t **data) {
    static uint8_t reply[16];
#ifdef HATSU_SLOT_STATUS
    if (setup->wValue == 0x0305 && setup->wLength >= 16) {
        hatsu_rx_report(reply);
        *data = reply;
        *len = sizeof(reply);
        return 0;
    }
#endif
#ifdef HATSU_ACTIONS
#ifdef HATSU_WIRELESS
    if (setup->wValue == 0x0304 && zmk_endpoint_get_selected().transport != ZMK_TRANSPORT_USB)
        return -EACCES;
#endif
    if (setup->wValue == 0x0304 && setup->wLength >= 16 && unlocked())
        return actions_get(data, len);
#endif
#ifdef HATSU_RADIO
    if (setup->wValue == 0x0303 && setup->wLength >= 16) {
        static uint8_t radio[16] = {3, 'H', 'R', 1};
        hatsu_radio_report(radio + 4);
        *data = radio;
        *len = sizeof(radio);
        return 0;
    }
#endif
#ifdef HATSU_DIAGNOSTICS
    if (setup->wValue == 0x0302 && setup->wLength >= 16) {
        static uint8_t battery[16] = {2, 'H', 'B', 1};
        hatsu_diagnostics(battery + 4);
        *data = battery;
        *len = sizeof(battery);
        return 0;
    }
#endif
    if (setup->wValue != 0x0301 || setup->wLength < sizeof(reply)) {
        return -ENOTSUP;
    }
    status_report(reply);
#ifdef HATSU_WIRELESS
    if (zmk_endpoint_get_selected().transport != ZMK_TRANSPORT_USB) reply[11] &= ~BIT(0);
#endif
    *data = reply;
    *len = sizeof(reply);
    return 0;
}

static int apply_preferences(const uint8_t *p) {
    uint32_t word = sys_get_le32(p + 4);
    if (memcmp(p, "\x01HS\x01", 4) || !fx_valid(word) || p[8] > 3 ||
        memcmp(p + 9, (uint8_t[7]){0}, 7)) return -EINVAL;
    hatsu_apply(word, p[8]);
    return 0;
}

#ifdef HATSU_WIRELESS
int hatsu_wireless_read(uint8_t id, uint8_t *out) {
    if (id == 1) status_report(out);
    else if (id == 2) {
        memcpy(out, "\x02HB\x01", 4);
        hatsu_diagnostics(out + 4);
    } else if (id == 4 && unlocked()) {
        uint8_t *src;
        int32_t len;
        if (actions_get(&src, &len) || len != 16) return -EINVAL;
        memcpy(out, src, 16);
    } else return -EACCES;
    return 0;
}

int hatsu_wireless_write(uint8_t id, const uint8_t *p) {
    if (!unlocked() || id != p[0]) return -EACCES;
    if (id == 1) return apply_preferences(p);
    return id == 4 ? actions_set(p) : -EINVAL;
}
#endif

static int configure(const struct device *dev, struct usb_setup_packet *setup, int32_t *len,
                     uint8_t **data) {
#ifdef HATSU_SLOT_STATUS
    if (setup->wValue == 0x0305 && *len == 16 && setup->wLength == 16)
        return hatsu_rx_set(*data, unlocked(), hatsu_status_word() & BIT(31));
#endif
#ifdef HATSU_WIRELESS
    if (zmk_endpoint_get_selected().transport != ZMK_TRANSPORT_USB) return -EACCES;
#endif
#ifdef CONFIG_SHIELD_HATSU_RECEIVER
    if (!(hatsu_status_word() & BIT(31))
#ifdef HATSU_SLOT_STATUS
        || atomic_get(&slots[0]) == HATSU_OFFLINE || atomic_get(&slots[1]) == HATSU_OFFLINE
#endif
    ) {
        return -EAGAIN;
    }
#endif
#ifdef HATSU_ACTIONS
    if (setup->wValue == 0x0304 && *len == 16 && setup->wLength == 16 && unlocked())
        return actions_set(*data);
#endif
    if (setup->wValue != 0x0301 || *len != 16 || setup->wLength != 16 || !unlocked()) {
        return -EACCES;
    }
    return apply_preferences(*data);
}

static const struct hid_ops ops = {.get_report = report, .set_report = configure};
static int init_companion(void) {
    const struct device *hid = device_get_binding("HID_1");
    if (!hid) {
        return -ENODEV;
    }
    usb_hid_register_device(hid, descriptor, sizeof(descriptor), &ops);
    return usb_hid_init(hid);
}
SYS_INIT(init_companion, APPLICATION, CONFIG_ZMK_USB_HID_INIT_PRIORITY);
