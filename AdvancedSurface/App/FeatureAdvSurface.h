// SPDX-License-Identifier: LGPL-2.1-or-later
// src/Mod/AdvancedSurface/App/FeatureAdvSurface.h
// ─────────────────────────────────────────────────────────────────────────────
//  Objet Document C++ : AdvancedSurfaceFeature
//  Surface avancée automobile — deux modes :
//   • Explicite  : profil orienté par la normale d'une surface de référence
//   • Réglée     : génératrices droites entre la spine et sa projection
//
//  Hérite de Part::Feature pour exposer une propriété Shape FreeCAD.
//
//  Propriétés publiques (affichées dans le panneau modèle) :
//   ─ Surface
//     SurfaceMode     : Enumeration (Explicite | Réglée)
//     RuledSubMode    : Enumeration (2 Courbes | Courbe+Référence | Courbe+Offset)
//
//   ─ Inputs
//     Spine           : LinkSub  — courbe directrice principale
//     RefSurface      : LinkSub  — surface de référence
//     Profile         : LinkSub  — profil explicite (optionnel, mode Explicite)
//     Curve2          : LinkSub  — 2e courbe directrice (mode Réglée 2 Courbes)
//
//   ─ Params
//     Direction       : Vector   — direction de l'offset (mode Réglée+Offset)
//     Offset          : Float    — amplitude de l'offset (mm)
//     ProfileLength   : Float    — longueur profil auto (mm)
//     NSections       : Integer  — sections pour ThruSections (Explicite)
//
//   ─ Build
//     MakeSolid       : Bool     — fermer les extrémités
//     UseContactMode  : Bool     — activer PipeShell/ContactOnSurface (Explicite)
// ─────────────────────────────────────────────────────────────────────────────

#ifndef ADVANCEDSURFACE_FEATUREADVSURFACE_H
#define ADVANCEDSURFACE_FEATUREADVSURFACE_H

#include "PreCompiled.h"

#include <App/PropertyLinks.h>
#include <App/PropertyStandard.h>
#include <App/PropertyUnits.h>
#include <Mod/Part/App/PartFeature.h>

namespace AdvancedSurface {

class FeatureAdvSurface : public Part::Feature
{
    PROPERTY_HEADER_WITH_OVERRIDE(AdvancedSurface::FeatureAdvSurface);

public:
    FeatureAdvSurface();
    ~FeatureAdvSurface() override = default;

    // ── Surface — mode principal ─────────────────────────────────────────────
    App::PropertyEnumeration SurfaceMode;      ///< Explicite | Réglée
    App::PropertyEnumeration RuledSubMode;     ///< 2Courbes | Courbe+Réf | Courbe+Offset

    // ── Entrées géométriques ─────────────────────────────────────────────────
    App::PropertyLinkSub     Spine;            ///< Edge/Wire directrice
    App::PropertyLinkSub     RefSurface;       ///< Face/Shell de référence
    App::PropertyLinkSub     Profile;          ///< Profil explicite (optionnel)
    App::PropertyLinkSub     Curve2;           ///< 2e courbe (mode 2 Courbes)

    // ── Paramètres scalaires ─────────────────────────────────────────────────
    App::PropertyVector      Direction;        ///< Direction d'offset
    App::PropertyFloat       Offset;           ///< Amplitude offset (mm)
    App::PropertyFloat       ProfileLength;    ///< Longueur profil auto (mm)
    App::PropertyInteger     NSections;        ///< Sections ThruSections

    // ── Options de construction ──────────────────────────────────────────────
    App::PropertyBool        MakeSolid;        ///< Fermer les extrémités
    App::PropertyBool        UseContactMode;   ///< BRepFill_ContactOnSurface

    // ── API FreeCAD ──────────────────────────────────────────────────────────
    App::DocumentObjectExecReturn* execute() override;
    short mustExecute() const override;

    const char* getViewProviderName() const override {
        return "PartGui::ViewProviderPartExt";
    }

private:
    // ── Helpers ──────────────────────────────────────────────────────────────

    /// Extrait un TopoDS_Shape depuis une App::PropertyLinkSub.
    static TopoDS_Shape shapeFromLinkSub(const App::PropertyLinkSub& prop);

    /// Construction surface explicite
    TopoDS_Shape buildExplicit();

    /// Construction surface réglée
    TopoDS_Shape buildRuled();

    // ── Enums ────────────────────────────────────────────────────────────────
    static const char* SurfaceModeEnums[];
    static const char* RuledSubModeEnums[];
};

} // namespace AdvancedSurface

#endif // ADVANCEDSURFACE_FEATUREADVSURFACE_H
