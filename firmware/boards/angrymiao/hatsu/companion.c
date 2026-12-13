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

static bool unlocked(void) {
    return zmk_studio_core_get_lock_state() == ZMK_STUDIO_CORE_LOCK_STATE_UNLOCKED;
}

static int report(const struct device *dev, struct usb_setup_packet *setup, int32_t *len,
                  uint8_t **data) {
    static uint8_t reply[16] = {1, 'H', 'S', 1};
#ifdef HATSU_ACTIONS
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
    uint32_t status = hatsu_status_word();
    sys_put_le32(hatsu_preferences(), reply + 4);
    reply[8] = hatsu_sleep_choice();
#ifdef CONFIG_SHIELD_HATSU_RECEIVER
    // ZMK allocates slots by pairing order, not physical side.
    reply[9] = status & BIT(31) ? atomic_get(&remote_level) : 255;
    reply[10] = status & BIT(31) ? atomic_get(&second_level) : 255;
#else
    reply[9] = hatsu_gauge_valid() ? zmk_battery_state_of_charge() : 255;
    reply[10] = status & BIT(31) ? atomic_get(&remote_level) : 255;
#endif
    reply[11] = (unlocked() ? 1 : 0) | (status & BIT(31) ? 2 : 0);
#ifdef HATSU_ACTIONS
    reply[11] |= BIT(3);
#endif
#ifdef HATSU_DIAGNOSTICS
    reply[11] |= BIT(2);
#endif
    reply[12] = BAR_HOST(status);
    reply[13] = BAR_LAYER(status);
    reply[14] = 1; // firmware major
    reply[15] = 1; // firmware minor, development
    *data = reply;
    *len = sizeof(reply);
    return 0;
}

static int configure(const struct device *dev, struct usb_setup_packet *setup, int32_t *len,
                     uint8_t **data) {
#ifdef CONFIG_SHIELD_HATSU_RECEIVER
    if (!(hatsu_status_word() & BIT(31))) {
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
    const uint8_t *p = *data;
    uint32_t word = sys_get_le32(p + 4);
    if (memcmp(p, "\x01HS\x01", 4) || !fx_valid(word) || p[8] > 3 ||
        memcmp(p + 9, (uint8_t[7]){0}, 7)) {
        return -EINVAL;
    }
    hatsu_apply(word, p[8]);
    return 0;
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
