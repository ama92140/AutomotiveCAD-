# src/Mod/Automotive/App/CMakeLists.txt
# ─────────────────────────────────────────────────────────────────────────────
#  Bibliothèque C++ non-GUI : AutomotiveApp
#  Contient :
#   - Les Feature C++ (objets Document)
#   - Le module Python d'extension (_AutomotiveApp)
#   - Accès OCCT pour la géométrie
# ─────────────────────────────────────────────────────────────────────────────

# ── Sources C++ ───────────────────────────────────────────────────────────────
set(AutomotiveApp_SRCS

    # --- Module FreeCAD (obligatoire) ---
    AppAutomotive.cpp          # init du module App + enregistrement des types
    PreCompiled.cpp            # header précompilé
    PreCompiled.h

    # --- Objets Document (Feature) ---
    FeatureVehicle.cpp         # AutomotiveVehicle : conteneur racine
    FeatureVehicle.h
    FeatureAxisSystem.cpp      # DRF ISO 4130
    FeatureAxisSystem.h
    FeatureWheel.cpp           # Roue paramétrique (géométrie OCCT)
    FeatureWheel.h
    FeatureChassis.cpp         # Châssis fil de fer
    FeatureChassis.h

    # --- Module Python (binding) ---
    AutomotiveAppPy.cpp        # PyInit_AutomotiveApp → import AutomotiveApp
    VehiclePy.cpp              # Wrapping Python de FeatureVehicle
    VehiclePy.h
    WheelPy.cpp
    WheelPy.h
)

# ── Bibliothèque partagée ─────────────────────────────────────────────────────
add_library(AutomotiveApp SHARED ${AutomotiveApp_SRCS})

# ── Alias (convention FreeCAD) ───────────────────────────────────────────────
add_library(Automotive::App ALIAS AutomotiveApp)

# ── Nom de sortie Windows (pas de "lib" préfixe) ──────────────────────────────
set_target_properties(AutomotiveApp PROPERTIES
    PREFIX          ""
    OUTPUT_NAME     "AutomotiveApp"
    DEBUG_POSTFIX   "_d"
)

# ── Headers précompilés (PCH) — accélère la compilation sous MSVC ─────────────
target_precompile_headers(AutomotiveApp PRIVATE PreCompiled.h)

# ── Includes ──────────────────────────────────────────────────────────────────
target_include_directories(AutomotiveApp
    PUBLIC
        $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}>
        $<INSTALL_INTERFACE:include/Mod/Automotive/App>
    PRIVATE
        ${FREECAD_INCLUDE_DIR}
        ${FREECAD_INCLUDE_DIR}/Base
        ${FREECAD_INCLUDE_DIR}/App
        ${PYCXX_INCLUDE_DIR}
        ${Python3_INCLUDE_DIRS}
        ${Boost_INCLUDE_DIRS}
        ${OpenCASCADE_INCLUDE_DIR}
)

# ── Liens ─────────────────────────────────────────────────────────────────────
target_link_libraries(AutomotiveApp
    PUBLIC
        FreeCAD::FreeCADApp
        Python3::Python
        Boost::filesystem
        Boost::system
    PRIVATE
        # FreeCAD Part (TopoShape, Part::Feature)
        PartApp
        # OCCT — noyau géométrique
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
        # Import/Export
        TKSTEP
        TKSTEPBase
        TKIGES
)

# ── Définitions compilateur ───────────────────────────────────────────────────
target_compile_definitions(AutomotiveApp
    PRIVATE
        AUTOMOTIVE_APP_EXPORT     # dllexport sur Windows
        # Supprime les warnings MSVC courants dans FreeCAD
        $<$<CXX_COMPILER_ID:MSVC>:_CRT_SECURE_NO_WARNINGS>
        $<$<CXX_COMPILER_ID:MSVC>:_SCL_SECURE_NO_WARNINGS>
        $<$<CXX_COMPILER_ID:MSVC>:NOMINMAX>
)

# ── Options MSVC spécifiques ─────────────────────────────────────────────────
if(MSVC)
    target_compile_options(AutomotiveApp PRIVATE
        /W3             # Niveau d'avertissement 3
        /WX-            # Ne pas traiter les warnings comme erreurs
        /MP             # Compilation parallèle
        /bigobj         # Fichiers .obj volumineux (templates OCCT)
        /EHsc           # Exceptions C++ standard
        /Zc:__cplusplus # Macro __cplusplus correcte
    )
endif()

# ── Installation ─────────────────────────────────────────────────────────────
install(TARGETS AutomotiveApp
    RUNTIME DESTINATION "${AUTOMOTIVE_INSTALL_DIR}"   # .dll Windows
    LIBRARY DESTINATION "${AUTOMOTIVE_INSTALL_DIR}"   # .so Linux/macOS
    ARCHIVE DESTINATION "lib"
)

install(FILES
    FeatureVehicle.h
    FeatureAxisSystem.h
    FeatureWheel.h
    FeatureChassis.h
    DESTINATION "include/Mod/Automotive/App"
)
