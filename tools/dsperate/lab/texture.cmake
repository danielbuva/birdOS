# SPDX-License-Identifier: GPL-2.0-or-later
add_executable(texture_cost "${CMAKE_CURRENT_LIST_DIR}/texture_cost.cpp")
target_link_libraries(texture_cost PRIVATE dsperate_core)
if(DSPERATE_PGO STREQUAL "use")
    target_link_options(texture_cost PRIVATE "-Wl,-Map,${CMAKE_BINARY_DIR}/texture.map")
endif()

# Diagnostic only. Compare the retained entry with a cold decode.
add_executable(cache_wrap EXCLUDE_FROM_ALL "${CMAKE_CURRENT_LIST_DIR}/cache_wrap.cpp")
target_link_libraries(cache_wrap PRIVATE dsperate_core)
target_compile_options(cache_wrap PRIVATE -fno-access-control)

# Two distinct palettes that share one hash slot.
add_executable(collision EXCLUDE_FROM_ALL "${CMAKE_CURRENT_LIST_DIR}/collision.cpp")
target_link_libraries(collision PRIVATE dsperate_core)
target_compile_options(collision PRIVATE -fno-access-control)

# Check rectangular remaps and the limit on optional sampling copies.
add_executable(texture_capacity EXCLUDE_FROM_ALL "${CMAKE_CURRENT_LIST_DIR}/texture_capacity.cpp")
target_link_libraries(texture_capacity PRIVATE dsperate_core)
target_compile_options(texture_capacity PRIVATE -fno-access-control)
