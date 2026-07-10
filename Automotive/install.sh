#!/bin/bash
# Installation du workbench Automotive dans FreeCAD
# Usage : bash install.sh [chemin_freecad_mods]

MODS_DEFAULT="$HOME/.local/share/FreeCAD/Mod"
MODS="${1:-$MODS_DEFAULT}"
DEST="$MODS/Automotive"

echo "Installation dans : $DEST"
mkdir -p "$DEST"
cp -r . "$DEST"
echo "✓ Workbench Automotive installé !"
echo "  Redémarrez FreeCAD et sélectionnez 'Automotive' dans la liste des workbenches."
