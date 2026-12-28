# SPDX-License-Identifier: GPL-2.0-or-later
add_executable(handheld "${CMAKE_CURRENT_LIST_DIR}/handheld.cpp")
target_link_libraries(handheld PRIVATE dsperate_core)
