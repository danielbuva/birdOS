# SPDX-License-Identifier: GPL-2.0-or-later
# Optional single LTO link of the three untimed switch checks. Build each
# source as a separate translation unit. Each invocation runs exactly one
# test in its own process. The normal and timing targets stay separate.
function(ds_lab_checks)
    set(inputs)
    foreach(program render3d_scenes again_scenes test_gpu)
        get_target_property(input ${program} SOURCES)
        if(NOT "${input}" MATCHES "^[a-z0-9_]+[.]cpp$")
            message(FATAL_ERROR "Unexpected test sources for ${program}")
        endif()
        set(path "${CMAKE_CURRENT_SOURCE_DIR}/${input}")
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${path}")
        file(READ "${path}" body)
        if(program STREQUAL "test_gpu")
            set(signature "()")
        else()
            set(signature "(int argc, char** argv)")
            # These two main functions return zero by falling off the end.
            # Supply that return explicitly in the renamed functions.
            if(NOT body MATCHES "\n}[ \n]*$")
                message(FATAL_ERROR "Check the end of ${path}")
            endif()
            string(REGEX REPLACE "\n}[ \n]*$" "\n  return 0;\n}\n" body "${body}")
        endif()
        set(entry "int main${signature} {")
        string(FIND "${body}" "${entry}" pos)
        if(pos LESS 0)
            message(FATAL_ERROR "Check the entry point in ${path}")
        endif()
        string(REPLACE "${entry}" "int check_${program}${signature} {" body "${body}")
        set(copy "${CMAKE_CURRENT_BINARY_DIR}/check_${program}.cpp")
        file(GENERATE OUTPUT "${copy}" CONTENT "${body}")
        list(APPEND inputs "${copy}")
    endforeach()
    add_executable(switch_checks EXCLUDE_FROM_ALL "${CMAKE_CURRENT_LIST_DIR}/checks.cpp" ${inputs})
    target_link_libraries(switch_checks PRIVATE dsperate_core)
    foreach(program render3d_scenes again_scenes test_gpu)
        add_custom_command(TARGET switch_checks POST_BUILD
            COMMAND "${CMAKE_COMMAND}" -E make_directory "$<TARGET_FILE_DIR:switch_checks>/checks/tests"
            COMMAND "${CMAKE_COMMAND}" -E create_symlink "../../$<TARGET_FILE_NAME:switch_checks>"
                    "$<TARGET_FILE_DIR:switch_checks>/checks/tests/${program}" VERBATIM)
    endforeach()
endfunction()
ds_lab_checks()
