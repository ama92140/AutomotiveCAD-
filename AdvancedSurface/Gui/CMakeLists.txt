# SPDX-License-Identifier: LGPL-2.1-or-later

set(AdvancedSurfaceGui_LIBS
    AdvancedSurface
    PartGui
    FreeCADGui
)

set(AdvancedSurfaceGuiIcon_SVG
    Resources/icons/AdvancedSurface_Workbench.svg
)

set(AdvancedSurfaceGui_SRCS
    AppAdvancedSurfaceGui.cpp
)

add_library(AdvancedSurfaceGui SHARED ${AdvancedSurfaceGui_SRCS} ${AdvancedSurfaceGuiIcon_SVG})

#if(FREECAD_USE_PCH)
    #target_precompile_headers(AdvancedSurfaceGui PRIVATE $<$<COMPILE_LANGUAGE:CXX>:"${CMAKE_SOURCE_DIR}/src/PreCompiled.h">)
#endif()

target_include_directories(
    AdvancedSurfaceGui
    PRIVATE
        ${CMAKE_BINARY_DIR}
        ${CMAKE_SOURCE_DIR}/src
        ${CMAKE_BINARY_DIR}/src
        ${CMAKE_CURRENT_BINARY_DIR}
        ${CMAKE_CURRENT_SOURCE_DIR}
)

target_link_directories(AdvancedSurfaceGui PUBLIC ${OCC_LIBRARY_DIR})
target_link_libraries(AdvancedSurfaceGui ${AdvancedSurfaceGui_LIBS})

if(FREECAD_WARN_ERROR)
    target_compile_warn_error(AdvancedSurfaceGui)
endif()

SET_BIN_DIR(AdvancedSurfaceGui AdvancedSurfaceGui /Mod/AdvancedSurface)
SET_PYTHON_PREFIX_SUFFIX(AdvancedSurfaceGui)

fc_copy_sources(
    AdvancedSurfaceGui
    "${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Mod/AdvancedSurface"
    ${AdvancedSurfaceGuiIcon_SVG}
)

install(TARGETS AdvancedSurfaceGui DESTINATION ${CMAKE_INSTALL_LIBDIR})
install(FILES ${AdvancedSurfaceGuiIcon_SVG} DESTINATION "${CMAKE_INSTALL_DATADIR}/Mod/AdvancedSurface/Resources/icons")
