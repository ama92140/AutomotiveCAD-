# SPDX-License-Identifier: LGPL-2.1-or-later

set(AdvancedSurface_LIBS
    FreeCADApp
    Part
    TKernel
    TKMath
    TKG2d
    TKG3d
    TKGeomBase
    TKBRep
    TKGeomAlgo
    TKTopAlgo
    TKPrim
    TKBO
    TKBool
    TKOffset
    TKMesh
    TKFillet
    TKShHealing
)

set(AdvancedSurface_SRCS
    AppAdvancedSurface.cpp
    FeatureAdvSurface.cpp
    SurfaceBuilderExplicit.cpp
    SurfaceBuilderRuled.cpp
    PreCompiled.h
    FeatureAdvSurface.h
    SurfaceBuilderExplicit.h
    SurfaceBuilderRuled.h
)

add_library(AdvancedSurface SHARED ${AdvancedSurface_SRCS})

#if(FREECAD_USE_PCH)
 #   target_precompile_headers(AdvancedSurface PRIVATE $<$<COMPILE_LANGUAGE:CXX>:"${CMAKE_SOURCE_DIR}/src/PreCompiled.h">)
#endif()

target_include_directories(
    AdvancedSurface
    PRIVATE
        ${CMAKE_BINARY_DIR}
        ${CMAKE_BINARY_DIR}/src
        ${CMAKE_SOURCE_DIR}/src
        ${CMAKE_CURRENT_BINARY_DIR}
        ${CMAKE_CURRENT_SOURCE_DIR}
)

target_link_directories(AdvancedSurface PUBLIC ${OCC_LIBRARY_DIR})
target_link_libraries(AdvancedSurface ${AdvancedSurface_LIBS})

if(FREECAD_WARN_ERROR)
    target_compile_warn_error(AdvancedSurface)
endif()

SET_BIN_DIR(AdvancedSurface AdvancedSurface /Mod/AdvancedSurface)
SET_PYTHON_PREFIX_SUFFIX(AdvancedSurface)
install(TARGETS AdvancedSurface DESTINATION ${CMAKE_INSTALL_LIBDIR})
