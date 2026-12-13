// Exercise the actual generated hook bodies, including ZMK's combo lookup builder.
#include "actions.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>
#define BIT(i) (1u << (i))
#define MAX(a,b) ((a) > (b) ? (a) : (b))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof(*(a)))
#define BUILD_ASSERT(e) _Static_assert(e, #e)
#define DT_NODELABEL(n) n
#define DEVICE_DT_NAME(n) #n
#define SLOT(n) (&n)
#define PRESS(k) ((struct zmk_behavior_binding){.behavior_dev="kp", .param1=(k)})
#define ZMK_BHV_HOLD_TAP_POSITION_NOT_USED 9999
#define ZMK_BHV_TAP_DANCE_POSITION_FREE UINT32_MAX
typedef uintptr_t mem_addr_t;
static void sys_bitfield_set_bit(mem_addr_t addr, int bit) { *(uint32_t *)addr |= BIT(bit); }
struct device { void *config; };
struct zmk_behavior_binding { const char *behavior_dev; uint32_t param1; };
struct combo_cfg {
    int key_position_len, key_positions[2], layer_mask, timeout_ms;
    struct zmk_behavior_binding behavior;
} combos[5];
uint32_t combo_lookup[52][1], candidates[1];
int pressed_keys_count, active_combo_count, fully_pressed_combo = INT16_MAX, timeout_task_timeout_at;
struct { uint32_t position; } active_tap_dances[1], active_hold_taps[1];
void *undecided_hold_tap;
struct behavior_hold_tap_config { int tapping_term_ms; } mod, layer;
struct behavior_macro_config {
    int count, default_wait_ms, default_tap_ms;
    struct zmk_behavior_binding bindings[12];
} macros[4];
struct behavior_tap_dance_config {
    int behavior_count, tapping_term_ms;
    struct zmk_behavior_binding behaviors[3];
} dances[4];
struct device mt={&mod}, lt={&layer}, hm1={macros}, hm2={macros+1}, hm3={macros+2}, hm4={macros+3};
struct device hd1={dances}, hd2={dances+1}, hd3={dances+2}, hd4={dances+3};
static void behavior_macro_init(const struct device *dev) {}
#include "hooks.inc"

int main(void) {
    struct actions p = {.mt=120, .lt=250, .combos={{16,17,0,45,0x7001b}},
                        .macros={{30,2,{0x70004,0x70005}}}, .dances={{210,2,{0x70006,0x70007}}}};
    assert(!hatsu_timing_idle() && !hatsu_dances_idle());
    active_hold_taps[0].position = ZMK_BHV_HOLD_TAP_POSITION_NOT_USED;
    active_tap_dances[0].position = ZMK_BHV_TAP_DANCE_POSITION_FREE;
    assert(hatsu_timing_idle() && hatsu_dances_idle() && hatsu_combos_idle());
    pressed_keys_count = 1;
    assert(!hatsu_combos_idle());
    pressed_keys_count = 0;
    active_combo_count = 1;
    assert(!hatsu_combos_idle());
    active_combo_count = 0;
    hatsu_timing(&p); hatsu_combos(&p); hatsu_dances(&p); hatsu_macros(&p);
    assert(mod.tapping_term_ms==120 && layer.tapping_term_ms==250);
    assert(combo_lookup[16][0]==1 && combo_lookup[17][0]==1);
    assert(macros[0].count==2 && macros[0].bindings[1].param1==0x70005);
    assert(dances[0].behavior_count==2 && dances[0].behaviors[0].param1==0x70006);
    p.combos[0] = (struct chord){19,20,1,70,0x70008};
    p.dances[0].count = p.macros[0].count = 0;
    hatsu_combos(&p); hatsu_dances(&p); hatsu_macros(&p);
    assert(!combo_lookup[16][0] && !combo_lookup[17][0] && combo_lookup[19][0]==1);
    assert(combos[0].layer_mask==2 && combos[0].behavior.param1==0x70008);
    assert(!macros[0].count && dances[0].behavior_count==1 && !dances[0].behaviors[0].param1);
    memset(p.combos,0,sizeof(p.combos));
    hatsu_combos(&p);
    for (int i=0;i<52;i++) assert(!combo_lookup[i][0]);
    puts("Live hooks passed: gesture guards, timing, replacement and removal");
}
