# SPDX-License-Identifier: GPL-2.0-or-later
# The lab alone needs access to the pending bin context and worker count.
add_executable(dispatch "${CMAKE_CURRENT_LIST_DIR}/dispatch.cpp")
target_compile_options(dispatch PRIVATE -fno-access-control)
target_link_libraries(dispatch PRIVATE dsperate_core)
if(DSPERATE_PGO STREQUAL "use")
    target_link_options(dispatch PRIVATE "-Wl,-Map,${CMAKE_BINARY_DIR}/dispatch.map")
endif()

add_executable(journal_cases "${CMAKE_CURRENT_LIST_DIR}/journal_cases.cpp")
target_link_libraries(journal_cases PRIVATE dsperate_core)
