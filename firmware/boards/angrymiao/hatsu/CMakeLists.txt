target_sources(app PRIVATE ${CMAKE_CURRENT_LIST_DIR}/recovery.c
                           ${CMAKE_CURRENT_LIST_DIR}/watchdog.c
                           ${CMAKE_CURRENT_LIST_DIR}/power.c
                           ${CMAKE_CURRENT_LIST_DIR}/indicator.c
                           ${CMAKE_CURRENT_LIST_DIR}/lights.c
                           ${CMAKE_CURRENT_LIST_DIR}/gauge.c)
zephyr_ld_options(-Wl,--wrap=sys_reboot)
if(HATSU_COMPANION)
  target_compile_definitions(app PRIVATE HATSU_COMPANION=1)
  if(HATSU_DIAGNOSTICS)
    if(HATSU_RADIO)
      target_compile_definitions(app PRIVATE HATSU_RADIO=1)
      zephyr_ld_options(-Wl,--wrap=lll_preempt_calc)
    endif()
    if(HATSU_GAUGE_WAKE)
      target_compile_definitions(app PRIVATE HATSU_GAUGE_WAKE=1)
    endif()
    target_compile_definitions(app PRIVATE HATSU_DIAGNOSTICS=1)
    target_sources(app PRIVATE ${CMAKE_CURRENT_LIST_DIR}/diagnostics.c)
  endif()
  if(CONFIG_ZMK_SPLIT_ROLE_CENTRAL)
    target_sources(app PRIVATE ${CMAKE_CURRENT_LIST_DIR}/companion.c)
  endif()
endif()
if(CONFIG_ZMK_SPLIT_ROLE_CENTRAL)
  target_sources(app PRIVATE ${CMAKE_CURRENT_LIST_DIR}/fn.c)
endif()
