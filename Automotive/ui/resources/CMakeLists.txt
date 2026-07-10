# src/Mod/Automotive/resources/CMakeLists.txt
# Internal workbench resources belong under data/Mod/Automotive/Resources.

set(AUTOMOTIVE_ICONS
    icons/AutomotiveWorkbench.svg
    icons/AutomotiveWorkbench.png
    icons/menu_voiture.svg
    icons/axis_system.svg
    icons/construction_point.svg
    icons/construction_line.svg
    icons/vehicle.svg
    icons/wheel.svg
)

add_custom_target(AutomotiveResources
    SOURCES ${AUTOMOTIVE_ICONS}
)

# Populate build tree like BIM
fc_copy_sources(AutomotiveResources
    "${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Mod/Automotive/Resources"
    ${AUTOMOTIVE_ICONS}
)

install(FILES ${AUTOMOTIVE_ICONS}
    DESTINATION "${CMAKE_INSTALL_DATADIR}/Mod/Automotive/Resources/icons"
)
