# SPDX-License-Identifier: GPL-2.0-or-later
add_executable(texture_cost "${CMAKE_CURRENT_LIST_DIR}/texture_cost.cpp")
target_link_libraries(texture_cost PRIVATE dsperate_core)
if(DSPERATE_PGO STREQUAL "use")
    target_link_options(texture_cost PRIVATE "-Wl,-Map,${CMAKE_BINARY_DIR}/texture.map")
endif()
