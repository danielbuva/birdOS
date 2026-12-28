# SPDX-License-Identifier: GPL-2.0-or-later
# A separate copy replaces just this translation unit at link time.
# Never put the pause in a measured or production executable.
set(gx_source "${PROJECT_SOURCE_DIR}/src/core/gpu/gpu3d.cpp")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${gx_source}")
file(READ "${gx_source}" gx_code)
set(launch "  if (raster_due_.load(std::memory_order_acquire)) {")
string(REPLACE "${launch}" "  if constexpr (ahead) ds_lab_geometry_gap();\n${launch}" gx_code "${gx_code}")
set(gx_test "${CMAKE_CURRENT_BINARY_DIR}/gpu3d_gap.cpp")
file(GENERATE OUTPUT "${gx_test}" CONTENT "extern \"C\" void ds_lab_geometry_gap();\n${gx_code}")
add_executable(handover EXCLUDE_FROM_ALL "${CMAKE_CURRENT_LIST_DIR}/handover.cpp" "${gx_test}")
target_link_libraries(handover PRIVATE dsperate_core)
target_compile_options(handover PRIVATE -fno-access-control)
