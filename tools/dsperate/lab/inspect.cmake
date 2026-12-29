# SPDX-License-Identifier: GPL-2.0-or-later
# Access control is disabled only in these test translation units.
foreach(prog geometry_worker list_state footprint order_cases fixed_cases segment_cases span_cases resolve_cases texture_cases coverage workers)
    add_executable(${prog} "${CMAKE_CURRENT_LIST_DIR}/${prog}.cpp")
    target_link_libraries(${prog} PRIVATE dsperate_core)
    target_compile_options(${prog} PRIVATE -fno-access-control)
endforeach()

# Replay the mixed pictures only after training the core.
add_executable(mixed_workers EXCLUDE_FROM_ALL "${CMAKE_CURRENT_LIST_DIR}/workers.cpp")
target_link_libraries(mixed_workers PRIVATE dsperate_core)
target_compile_options(mixed_workers PRIVATE -fno-access-control)
target_compile_definitions(mixed_workers PRIVATE DS_LAB_MIXED_WORKERS)

# These two drivers exercise the limits of AArch64 batches.
foreach(prog span_boundaries batches)
    add_executable(${prog} EXCLUDE_FROM_ALL "${CMAKE_CURRENT_LIST_DIR}/${prog}.cpp")
    target_link_libraries(${prog} PRIVATE dsperate_core)
    target_compile_options(${prog} PRIVATE -fno-access-control)
endforeach()
add_executable(palette_cost EXCLUDE_FROM_ALL "${CMAKE_CURRENT_LIST_DIR}/palette_cost.cpp")
target_link_libraries(palette_cost PRIVATE dsperate_core)
target_compile_options(palette_cost PRIVATE -fno-access-control)
include("${CMAKE_CURRENT_LIST_DIR}/handover.cmake")

# Keep the protected-page test out of portable and production targets.
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    add_executable(split_case EXCLUDE_FROM_ALL "${CMAKE_CURRENT_LIST_DIR}/split_case.cpp")
    target_link_libraries(split_case PRIVATE dsperate_core)
endif()
