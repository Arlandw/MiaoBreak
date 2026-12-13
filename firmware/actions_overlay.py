"""Adapt the pinned ZMK copy in the build directory only. Keep native event ordering."""
from pathlib import Path
import re
import sys

src = Path(sys.argv[1] if len(sys.argv)>1 else "actions-src") / "app/src"
common = """
#include "actions.h"
#define PRESS(k) ((struct zmk_behavior_binding){.behavior_dev = DEVICE_DT_NAME(DT_NODELABEL(kp)), .param1 = (k)})
#define SLOT(n) DEVICE_DT_GET(DT_NODELABEL(n))
"""

def adapt(file, changes, hook):
    path = src / (file + ".c")
    text = path.read_text()
    for old, new in changes:
        if text.count(old) != 1:
            raise RuntimeError(f"Unexpected ZMK source in {file}: {old}")
        text = text.replace(old, new)
    path.write_text(common + text + hook)

def mutable(name):
    decl = "static const struct " + name
    return decl, decl.replace("const ", "")

adapt("behaviors/behavior_hold_tap", [mutable("behavior_hold_tap_config behavior_hold_tap_config_")], """
bool hatsu_timing_idle(void) {
    for (int i = 0; i < ARRAY_SIZE(active_hold_taps); i++) {
        if (active_hold_taps[i].position != ZMK_BHV_HOLD_TAP_POSITION_NOT_USED) return false;
    }
    return undecided_hold_tap == NULL;
}
void hatsu_timing(const struct actions *p) {
    ((struct behavior_hold_tap_config *)SLOT(mt)->config)->tapping_term_ms = p->mt;
    ((struct behavior_hold_tap_config *)SLOT(lt)->config)->tapping_term_ms = p->lt;
}
""")
adapt("behaviors/behavior_macro", [
    mutable("behavior_macro_config behavior_macro_config_"),
    ("    const struct behavior_macro_config *cfg = macro->config;", """
    // Studio can read metadata concurrently. These slots never take parameters.
    if (macro == SLOT(hm1) || macro == SLOT(hm2) || macro == SLOT(hm3) || macro == SLOT(hm4))
        return zmk_behavior_get_empty_param_metadata(macro, param_metadata);
    const struct behavior_macro_config *cfg = macro->config;"""),
    ("    queue_macro(&event, cfg->bindings, trigger_state, binding);", """
    // Reserve room for both edges of every tap before starting another sequence.
    extern struct k_msgq zmk_behavior_queue_msgq;
    if (k_msgq_num_free_get(&zmk_behavior_queue_msgq) >= 2 * trigger_state.count) {
        queue_macro(&event, cfg->bindings, trigger_state, binding);
    }""")], """
void hatsu_macros(const struct actions *p) {
    const struct device *slots[] = {SLOT(hm1), SLOT(hm2), SLOT(hm3), SLOT(hm4)};
    for (int i = 0; i < 4; i++) {
        struct behavior_macro_config *cfg = (void *)slots[i]->config;
        cfg->count = p->macros[i].count;
        cfg->default_wait_ms = p->macros[i].wait;
        cfg->default_tap_ms = 15;
        for (int j = 0; j < cfg->count; j++) cfg->bindings[j] = PRESS(p->macros[i].keys[j]);
        behavior_macro_init(slots[i]);
    }
}
""")
dance_binding = re.search(r"static const struct zmk_behavior_binding +(?=\\\n +behavior_tap_dance_config_)",
                          (src / "behaviors/behavior_tap_dance.c").read_text()).group()
adapt("behaviors/behavior_tap_dance", [
    mutable("behavior_tap_dance_config behavior_tap_dance_config_"),
    (dance_binding, dance_binding.replace("const ", ""))], """
bool hatsu_dances_idle(void) {
    for (int i = 0; i < ARRAY_SIZE(active_tap_dances); i++) {
        if (active_tap_dances[i].position != ZMK_BHV_TAP_DANCE_POSITION_FREE) return false;
    }
    return true;
}
void hatsu_dances(const struct actions *p) {
    const struct device *slots[] = {SLOT(hd1), SLOT(hd2), SLOT(hd3), SLOT(hd4)};
    for (int i = 0; i < 4; i++) {
        struct behavior_tap_dance_config *cfg = (void *)slots[i]->config;
        cfg->behavior_count = MAX(1, p->dances[i].count);
        cfg->tapping_term_ms = p->dances[i].term;
        struct zmk_behavior_binding *bindings = (void *)cfg->behaviors;
        bindings[0] = (struct zmk_behavior_binding){.behavior_dev = DEVICE_DT_NAME(DT_NODELABEL(none))};
        for (int j = 0; j < p->dances[i].count; j++) bindings[j] = PRESS(p->dances[i].keys[j]);
    }
}
""")
adapt("combo", [mutable("combo_cfg combos[]"), ("""    for (int i = 0; i < ARRAY_SIZE(combos); i++) {
        initialize_combo(i);
    }""", "    hatsu_actions_init();")], """
bool hatsu_combos_idle(void) {
    return !pressed_keys_count && !active_combo_count && fully_pressed_combo == INT16_MAX;
}
void hatsu_combos(const struct actions *p) {
    BUILD_ASSERT(ARRAY_SIZE(combos) == ARRAY_SIZE(p->combos));
    memset(combo_lookup, 0, sizeof(combo_lookup));
    memset(candidates, 0, sizeof(candidates));
    timeout_task_timeout_at = 0;
    for (int i = 0; i < ARRAY_SIZE(combos); i++) {
        const struct chord *c = &p->combos[i];
        combos[i].key_position_len = c->key ? 2 : 0;
        combos[i].key_positions[0] = c->a;
        combos[i].key_positions[1] = c->b;
        combos[i].layer_mask = BIT(c->layer);
        combos[i].timeout_ms = c->timeout;
        combos[i].behavior = PRESS(c->key);
        initialize_combo(i);
    }
}
""")
