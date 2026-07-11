# SPDX-License-Identifier: LGPL-2.1-or-later
# src/Mod/Automotive/CMakeLists.txt
#
# FreeCAD-native layout, inspired by Surface/PartDesign:
#   - optional C++ App/Gui libraries
#   - one AutomotiveScripts target for Python/runtime files
#   - resources copied to ${CMAKE_BINARY_DIR}/Mod/Automotive
#   - install rules for the runtime workbench

option(BUILD_AUTOMOTIVE_APP "Build the optional Automotive C++ App library" OFF)
option(BUILD_AUTOMOTIVE_GUI "Build the optional Automotive C++ Gui library" OFF)

if(BUILD_AUTOMOTIVE_APP)
    add_subdirectory(App)
endif()

if(BUILD_AUTOMOTIVE_GUI AND BUILD_GUI)
    add_subdirectory(Gui)
endif()

set(Automotive_RootFiles
    Init.py
    InitGui.py
    Automotive.py
    AutomotiveCommands.py
    ArchLateraleCommands.py
    package.xml
    README.md
    PATCH_NOTES.txt
)

set(Automotive_RuntimeDirs
    ai
    commands
    core
    docs
    ergo_data
    features
    services
    tests
    translations
    ui
    viewproviders
    _legacy
)

set(Automotive_Scripts ${Automotive_RootFiles})

foreach(_dir IN LISTS Automotive_RuntimeDirs)
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${_dir}")
        file(GLOB_RECURSE _files
            RELATIVE "${CMAKE_CURRENT_SOURCE_DIR}"
            CONFIGURE_DEPENDS
            "${CMAKE_CURRENT_SOURCE_DIR}/${_dir}/*"
        )
        list(APPEND Automotive_Scripts ${_files})
    endif()
endforeach()

list(FILTER Automotive_Scripts EXCLUDE REGEX "(^|/)__pycache__(/|$)")
list(FILTER Automotive_Scripts EXCLUDE REGEX "\\.pyc$")
list(FILTER Automotive_Scripts EXCLUDE REGEX "(^|/)CMakeLists\\.txt$")
list(FILTER Automotive_Scripts EXCLUDE REGEX "(^|/)\\.claude(/|$)")
list(REMOVE_DUPLICATES Automotive_Scripts)

add_custom_target(AutomotiveScripts ALL
    SOURCES ${Automotive_Scripts}
)

source_group(TREE "${CMAKE_CURRENT_SOURCE_DIR}" FILES ${Automotive_Scripts})

fc_target_copy_resource(AutomotiveScripts
    "${CMAKE_CURRENT_SOURCE_DIR}"
    "${CMAKE_BINARY_DIR}/Mod/Automotive"
    ${Automotive_Scripts}
)

install(
    FILES
        ${Automotive_RootFiles}
    DESTINATION
        Mod/Automotive
)

foreach(_dir IN LISTS Automotive_RuntimeDirs)
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${_dir}")
        install(DIRECTORY "${_dir}"
            DESTINATION Mod/Automotive
            PATTERN "__pycache__" EXCLUDE
            PATTERN "*.pyc" EXCLUDE
            PATTERN "CMakeLists.txt" EXCLUDE
            PATTERN ".claude" EXCLUDE
        )
    endif()
endforeach()
