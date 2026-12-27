# SPDX-License-Identifier: GPL-2.0-or-later
# Only the standalone test is allowed to inspect the private carrier fields.
add_executable(fixed_cases "${CMAKE_CURRENT_LIST_DIR}/fixed_cases.cpp")
target_link_libraries(fixed_cases PRIVATE dsperate_core)
target_compile_options(fixed_cases PRIVATE -fno-access-control)
