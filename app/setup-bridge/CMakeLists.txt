# SPDX-License-Identifier: GPL-3.0-or-later
# C++ QML plugin for org.raye.setup: NDJSON bridge to /usr/libexec/raye-installer-daemon.
find_package(Qt6 6.8 REQUIRED COMPONENTS Core Qml Quick QuickWidgets Widgets)

add_library(rayesetupbridge_core STATIC
    installerdaemonbridge.h
    installerdaemonbridge.cpp
)
set_target_properties(rayesetupbridge_core PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_link_libraries(rayesetupbridge_core PUBLIC Qt6::Core)
target_include_directories(rayesetupbridge_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}")

add_library(rayesetuperrorbox STATIC errorbox.h errorbox.cpp)
set_target_properties(rayesetuperrorbox PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_link_libraries(rayesetuperrorbox PUBLIC Qt6::Widgets)
target_include_directories(rayesetuperrorbox PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}")

add_library(rayesetupkeyboard STATIC keyboardroom.h keyboardroom.cpp keyboardpath.h keyboardpath.cpp)
set_target_properties(rayesetupkeyboard PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_link_libraries(rayesetupkeyboard PUBLIC Qt6::Quick Qt6::QuickWidgets)
target_include_directories(rayesetupkeyboard PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}")

add_library(rayesetupplugin MODULE plugin.cpp)
set_target_properties(rayesetupplugin PROPERTIES
    OUTPUT_NAME "rayesetupplugin"
    PREFIX "lib"
)
target_link_libraries(rayesetupplugin PRIVATE rayesetupbridge_core rayesetuperrorbox rayesetupkeyboard
    Qt6::Core Qt6::Qml)

# Staged under a fixed path inside debian/tmp so debian/raye-paths maps it
# into usr/lib/${DEB_HOST_MULTIARCH}/qt6/qml/org/raye/setup/librayesetupplugin.so.
install(TARGETS rayesetupplugin
    LIBRARY DESTINATION lib/raye-setup-plugin
)

if(BUILD_TESTING)
    find_package(Qt6 6.8 REQUIRED COMPONENTS Test)
    add_executable(tst_installer_bridge tst_installer_bridge.cpp)
    target_link_libraries(tst_installer_bridge PRIVATE rayesetupbridge_core Qt6::Core Qt6::Test)
    target_compile_definitions(tst_installer_bridge PRIVATE
        RAYE_RELEASE_DAEMON_PATH="${CMAKE_SOURCE_DIR}/backend/target/release/raye-installer-daemon"
    )
    add_test(NAME installer-daemon-bridge COMMAND tst_installer_bridge)

    add_executable(tst_error_box tst_error_box.cpp)
    target_link_libraries(tst_error_box PRIVATE rayesetuperrorbox Qt6::Test)
    add_test(NAME setup-error-box COMMAND tst_error_box)
    set_tests_properties(setup-error-box PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=offscreen")

    foreach(name room path)
        add_executable(tst_keyboard_${name} tst_keyboard_${name}.cpp)
        target_link_libraries(tst_keyboard_${name} PRIVATE rayesetupkeyboard Qt6::Test)
        add_test(NAME setup-keyboard-${name} COMMAND tst_keyboard_${name})
        set_tests_properties(setup-keyboard-${name} PROPERTIES
            ENVIRONMENT "QT_QPA_PLATFORM=offscreen;QT_QUICK_BACKEND=software")
    endforeach()
endif()
