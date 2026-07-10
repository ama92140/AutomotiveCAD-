# src/Mod/Automotive/Gui/CMakeLists.txt
# ─────────────────────────────────────────────────────────────────────────────
#  Bibliothèque C++ GUI : AutomotiveGui
#  Contient :
#   - ViewProvider C++ (rendu 3D, icônes arbre)
#   - Commandes natives C++ (complémentaires aux commandes Python)
#   - Panels Qt (Task Panels haute performance)
#   - Module Python _AutomotiveGui
# ─────────────────────────────────────────────────────────────────────────────

# ── Fichiers Qt (nécessitent MOC/RCC) ────────────────────────────────────────
set(AutomotiveGui_UIS
    # Formulaires Qt Designer — générés par uic
    panels/DlgNewVehicle.ui
    panels/DlgWheelProperties.ui
)

set(AutomotiveGui_QRC
    resources/Automotive.qrc    # icônes, shaders, templates
)

# ── Sources C++ ───────────────────────────────────────────────────────────────
set(AutomotiveGui_SRCS

    # --- Module FreeCAD GUI ---
    AppAutomotiveGui.cpp        # init module Gui
    PreCompiled.cpp
    PreCompiled.h

    # --- ViewProviders ---
    ViewProviderVehicle.cpp     # Rendu 3D du véhicule + arbre
    ViewProviderVehicle.h
    ViewProviderAxisSystem.cpp  # Plans de référence semi-transparents
    ViewProviderAxisSystem.h
    ViewProviderWheel.cpp       # Rendu roue (couleur pneu/jante)
    ViewProviderWheel.h

    # --- Commandes Qt ---
    CommandVehicle.cpp          # Cmd_NewVehicle, Cmd_AxisSystem
    CommandWheel.cpp            # Cmd_Wheel, Cmd_WheelSet

    # --- Task Panels ---
    panels/TaskNewVehicle.cpp
    panels/TaskNewVehicle.h
    panels/TaskWheelProperties.cpp
    panels/TaskWheelProperties.h

    # --- Module Python GUI ---
    AutomotiveGuiPy.cpp         # PyInit_AutomotiveGui
)

# ── Bibliothèque partagée ─────────────────────────────────────────────────────
add_library(AutomotiveGui SHARED
    ${AutomotiveGui_SRCS}
    ${AutomotiveGui_UIS}
    ${AutomotiveGui_QRC}
)

add_library(Automotive::Gui ALIAS AutomotiveGui)

set_target_properties(AutomotiveGui PROPERTIES
    PREFIX          ""
    OUTPUT_NAME     "AutomotiveGui"
    DEBUG_POSTFIX   "_d"
    AUTOMOC         ON
    AUTOUIC         ON
    AUTORCC         ON
)

# ── Headers précompilés ───────────────────────────────────────────────────────
target_precompile_headers(AutomotiveGui PRIVATE PreCompiled.h)

# ── Includes ──────────────────────────────────────────────────────────────────
target_include_directories(AutomotiveGui
    PUBLIC
        $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}>
        $<INSTALL_INTERFACE:include/Mod/Automotive/Gui>
    PRIVATE
        ${CMAKE_CURRENT_BINARY_DIR}          # fichiers générés par uic/moc
        ${FREECAD_INCLUDE_DIR}
        ${FREECAD_INCLUDE_DIR}/Gui
        ${FREECAD_INCLUDE_DIR}/App
        ${FREECAD_INCLUDE_DIR}/Base
        ${PYCXX_INCLUDE_DIR}
        ${Python3_INCLUDE_DIRS}
        ${OpenCASCADE_INCLUDE_DIR}
        # Include App du même module
        ${CMAKE_CURRENT_SOURCE_DIR}/../App
)

# ── Liens ─────────────────────────────────────────────────────────────────────
target_link_libraries(AutomotiveGui
    PUBLIC
        Automotive::App
        FreeCAD::FreeCADApp
        FreeCAD::FreeCADGui
        Qt${FREECAD_QT_VERSION}::Core
        Qt${FREECAD_QT_VERSION}::Widgets
        Python3::Python
    PRIVATE
        # OCCT visualisation
        TKService
        TKV3d
        TKOpenGl
        TKMeshVS
        # OCCT géométrie (pour les ViewProviders)
        TKernel
        TKMath
        TKBRep
        TKGeomAlgo
        TKTopAlgo
)

# ── Définitions ───────────────────────────────────────────────────────────────
target_compile_definitions(AutomotiveGui
    PRIVATE
        AUTOMOTIVE_GUI_EXPORT
        $<$<CXX_COMPILER_ID:MSVC>:_CRT_SECURE_NO_WARNINGS>
        $<$<CXX_COMPILER_ID:MSVC>:_SCL_SECURE_NO_WARNINGS>
        $<$<CXX_COMPILER_ID:MSVC>:NOMINMAX>
)

# ── Options MSVC ─────────────────────────────────────────────────────────────
if(MSVC)
    target_compile_options(AutomotiveGui PRIVATE
        /W3 /WX- /MP /bigobj /EHsc /Zc:__cplusplus
    )
endif()

# ── Installation ─────────────────────────────────────────────────────────────
install(TARGETS AutomotiveGui
    RUNTIME DESTINATION "${AUTOMOTIVE_INSTALL_DIR}"
    LIBRARY DESTINATION "${AUTOMOTIVE_INSTALL_DIR}"
    ARCHIVE DESTINATION "lib"
)
