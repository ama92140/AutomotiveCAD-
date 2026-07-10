# SPDX-License-Identifier: LGPL-2.1-or-later
# src/Mod/Automotive/Scripts/CMakeLists.txt
#
# Deploiement runtime du workbench Automotive, selon l'esprit des workbenchs
# natifs FreeCAD : un target AutomotiveScripts visible dans Visual Studio et
# une copie propre vers build/Mod/Automotive puis install/Mod/Automotive.
#
# Correction V2 : Automotive_RuntimeFiles est relatif a src/Mod/Automotive,
# alors que ce CMakeLists.txt est execute depuis src/Mod/Automotive/Scripts.
# Pour le champ SOURCES et source_group(), on utilise donc une liste absolue.
# Pour fc_target_copy_resource(), on garde la liste relative.

set(Automotive_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/..")
set(Automotive_DEST_DIR   "${CMAKE_BINARY_DIR}/Mod/Automotive")

# Fichiers runtime Python / ressources uniquement.
# On exclut App, Gui, CMake, caches, tests, docs et anciens brouillons.
file(GLOB_RECURSE Automotive_RuntimeFiles RELATIVE "${Automotive_SOURCE_DIR}"
    "${Automotive_SOURCE_DIR}/*.py"
    "${Automotive_SOURCE_DIR}/*.svg"
    "${Automotive_SOURCE_DIR}/*.png"
    "${Automotive_SOURCE_DIR}/*.qss"
    "${Automotive_SOURCE_DIR}/*.json"
    "${Automotive_SOURCE_DIR}/*.txt"
    "${Automotive_SOURCE_DIR}/*.md"
    "${Automotive_SOURCE_DIR}/*.xml"
    "${Automotive_SOURCE_DIR}/*.stp"
    "${Automotive_SOURCE_DIR}/*.step"
)

list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)App/")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)Gui/")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)Scripts/")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)tests/")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)docs/")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)__pycache__/")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)\\.claude/")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)_legacy/")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)commands/cmd_adv_.*\\.py$")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)features/obj_adv_.*\\.py$")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)viewproviders/vp_adv_.*\\.py$")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)core/geometry/adv_sweep_builder\\.py$")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "(^|/)ui/panels/adv_sweep_panel\\.py$")
list(FILTER Automotive_RuntimeFiles EXCLUDE REGEX "\\.pyc$")

set(Automotive_RuntimeSources)
foreach(_runtime_file IN LISTS Automotive_RuntimeFiles)
    list(APPEND Automotive_RuntimeSources "${Automotive_SOURCE_DIR}/${_runtime_file}")
endforeach()

add_custom_target(AutomotiveScripts ALL
    SOURCES ${Automotive_RuntimeSources}
)

source_group(TREE "${Automotive_SOURCE_DIR}" FILES ${Automotive_RuntimeSources})

fc_target_copy_resource(AutomotiveScripts
    "${Automotive_SOURCE_DIR}"
    "${Automotive_DEST_DIR}"
    ${Automotive_RuntimeFiles}
)

install(DIRECTORY "${Automotive_SOURCE_DIR}/"
    DESTINATION "${AUTOMOTIVE_INSTALL_DIR}"
    FILES_MATCHING
        PATTERN "*.py"
        PATTERN "*.svg"
        PATTERN "*.png"
        PATTERN "*.qss"
        PATTERN "*.json"
        PATTERN "*.txt"
        PATTERN "*.md"
        PATTERN "*.xml"
        PATTERN "*.stp"
        PATTERN "*.step"
    PATTERN "App" EXCLUDE
    PATTERN "Gui" EXCLUDE
    PATTERN "Scripts" EXCLUDE
    PATTERN "tests" EXCLUDE
    PATTERN "docs" EXCLUDE
    PATTERN "__pycache__" EXCLUDE
    PATTERN ".claude" EXCLUDE
    PATTERN "_legacy" EXCLUDE
    PATTERN "cmd_adv_*.py" EXCLUDE
    PATTERN "obj_adv_*.py" EXCLUDE
    PATTERN "vp_adv_*.py" EXCLUDE
    PATTERN "adv_sweep_builder.py" EXCLUDE
    PATTERN "adv_sweep_panel.py" EXCLUDE
    PATTERN "*.pyc" EXCLUDE
)
