# SPDX-License-Identifier: GPL-2.0-or-later
add_executable(drawing "${CMAKE_CURRENT_LIST_DIR}/drawing.cpp")
target_compile_definitions(drawing PRIVATE DS_DRAWING_LAB=1)
target_link_libraries(drawing PRIVATE dsperate_core)
foreach(prog raster_cost geometry_cost layers_cost display_cost)
    set(source "${CMAKE_CURRENT_LIST_DIR}/${prog}.cpp")
    target_sources(drawing PRIVATE "${source}")
    add_executable(${prog} "${source}")
    target_link_libraries(${prog} PRIVATE dsperate_core)
endforeach()

# GCC asks for counts even for objects the static linker never selects.
if(DSPERATE_PGO STREQUAL "use")
    target_link_options(drawing PRIVATE "-Wl,-Map,${CMAKE_BINARY_DIR}/drawing.map")
endif()

# These additional mixed pictures never contribute to the training profile.
add_executable(varied_cost "${CMAKE_CURRENT_LIST_DIR}/varied_cost.cpp")
target_link_libraries(varied_cost PRIVATE dsperate_core)

# Keep the controlled grid out of the training workload too.
add_executable(grid_cost "${CMAKE_CURRENT_LIST_DIR}/grid_cost.cpp")
target_link_libraries(grid_cost PRIVATE dsperate_core)
