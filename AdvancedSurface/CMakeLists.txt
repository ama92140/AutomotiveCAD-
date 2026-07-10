# SPDX-License-Identifier: LGPL-2.1-or-later
# src/Mod/AdvancedSurface/CMakeLists.txt
#
# FreeCAD-native layout, inspired by Surface/PartDesign.
# C++ App/Gui are optional while the Python workbench is stabilized.

option(BUILD_ADVANCED_SURFACE_APP "Build the optional AdvancedSurface C++ App library" OFF)
option(BUILD_ADVANCED_SURFACE_GUI "Build the optional AdvancedSurface C++ Gui library" OFF)

if(BUILD_ADVANCED_SURFACE_APP)
    add_subdirectory(App)
endif()

if(BUILD_ADVANCED_SURFACE_GUI AND BUILD_GUI)
    add_subdirectory(Gui)
endif()

set(AdvancedSurface_Scripts
    Init.py
    InitGui.py
    AdvancedSurfaceCommands.py
    AdvancedSurfaceFeatures.py
    SweepFeature.py
    FillFeature.py
    ThroughCurvesFeature.py
    OffsetSurfaceFeature.py
    BlendSurfaceFeature.py
    TaskPanelSweep.py
    TaskPanelFill.py
    TaskPanelLoft.py
    TaskPanelThroughCurves.py
    TaskPanelOffsetSurface.py
    TaskPanelBlendSurface.py
    package.xml
    MigratedFromAutomotive.md
)

set(AdvancedSurface_Resources
    Gui/Resources/icons/AdvancedSurface_Workbench.svg
)

add_custom_target(AdvancedSurfaceScripts ALL
    SOURCES
        ${AdvancedSurface_Scripts}
        ${AdvancedSurface_Resources}
)

source_group(TREE "${CMAKE_CURRENT_SOURCE_DIR}" FILES
    ${AdvancedSurface_Scripts}
    ${AdvancedSurface_Resources}
)

fc_target_copy_resource(AdvancedSurfaceScripts
    "${CMAKE_CURRENT_SOURCE_DIR}"
    "${CMAKE_BINARY_DIR}/Mod/AdvancedSurface"
    ${AdvancedSurface_Scripts}
    ${AdvancedSurface_Resources}
)

install(
    FILES
        ${AdvancedSurface_Scripts}
    DESTINATION
        Mod/AdvancedSurface
)

install(
    FILES
        ${AdvancedSurface_Resources}
    DESTINATION
        Mod/AdvancedSurface/Gui/Resources/icons
)
