// SPDX-License-Identifier: LGPL-2.1-or-later
// src/Mod/Automotive/App/FeatureAdvSurface.cpp
// ─────────────────────────────────────────────────────────────────────────────
//  Objet Document : AutomotiveAdvSurface.
//
//  Délègue entièrement la construction géométrique à :
//   · SurfaceBuilderExplicit  (mode Explicite)
//   · SurfaceBuilderRuled     (mode Réglée)
//
//  Gestion des erreurs :
//   - Une exception OCCT ou FreeCAD dans execute() renvoie un App::Error.
//   - Les shapes Null ou invalides déclenchent un avertissement console.
// ─────────────────────────────────────────────────────────────────────────────

#include "PreCompiled.h"
#include "FeatureAdvSurface.h"
#include "SurfaceBuilderExplicit.h"
#include "SurfaceBuilderRuled.h"

// ── OCCT topology ────────────────────────────────────────────────────────────
#include <BRep_Builder.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <TopoDS_Shape.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>

// ── FreeCAD ──────────────────────────────────────────────────────────────────
#include <App/DocumentObjectExecReturn.h>
#include <Base/Console.h>
#include <Base/Exception.h>

// ── Part ─────────────────────────────────────────────────────────────────────
#include <Mod/Part/App/TopoShape.h>

using namespace Automotive;

// ─────────────────────────────────────────────────────────────────────────────
//  Enums
// ─────────────────────────────────────────────────────────────────────────────

const char* FeatureAdvSurface::SurfaceModeEnums[] = {
    "Explicite",  // 0
    "Réglée",     // 1
    nullptr
};

const char* FeatureAdvSurface::RuledSubModeEnums[] = {
    "2 Courbes",          // 0 — TWO_CURVES
    "Courbe + Référence", // 1 — CURVE_AND_REF_SURFACE
    "Courbe + Offset",    // 2 — CURVE_AND_TRANSLATED
    nullptr
};

// ─────────────────────────────────────────────────────────────────────────────
//  Macro PROPERTY_SOURCE
// ─────────────────────────────────────────────────────────────────────────────

PROPERTY_SOURCE(Automotive::FeatureAdvSurface, Part::Feature)

// ─────────────────────────────────────────────────────────────────────────────
//  Constructeur
// ─────────────────────────────────────────────────────────────────────────────

FeatureAdvSurface::FeatureAdvSurface()
{
    // ── Mode de construction ─────────────────────────────────────────────────
    ADD_PROPERTY_TYPE(
        SurfaceMode, (0L), "Surface",
        App::Prop_None, "Mode de construction : Explicite ou Réglée");
    SurfaceMode.setEnums(SurfaceModeEnums);

    ADD_PROPERTY_TYPE(
        RuledSubMode, (0L), "Surface",
        App::Prop_None, "Sous-mode de la surface réglée");
    RuledSubMode.setEnums(RuledSubModeEnums);

    // ── Entrées géométriques ─────────────────────────────────────────────────
    ADD_PROPERTY_TYPE(
        Spine, (nullptr, nullptr), "Inputs",
        App::Prop_None, "Courbe directrice (spine)");

    ADD_PROPERTY_TYPE(
        RefSurface, (nullptr, nullptr), "Inputs",
        App::Prop_None, "Surface de référence pour l'orientation du profil");

    ADD_PROPERTY_TYPE(
        Profile, (nullptr, nullptr), "Inputs",
        App::Prop_None, "Profil explicite (optionnel — sinon segment auto)");

    ADD_PROPERTY_TYPE(
        Curve2, (nullptr, nullptr), "Inputs",
        App::Prop_None, "Deuxième courbe directrice (mode Réglée 2 Courbes)");

    // ── Scalaires ────────────────────────────────────────────────────────────
    ADD_PROPERTY_TYPE(
        Direction, (Base::Vector3d(0, 0, 1)), "Params",
        App::Prop_None, "Direction de l'offset (mode Réglée + Offset)");

    ADD_PROPERTY_TYPE(
        Offset, (30.0), "Params",
        App::Prop_None, "Amplitude de l'offset (mm)");

    ADD_PROPERTY_TYPE(
        ProfileLength, (30.0), "Params",
        App::Prop_None, "Longueur du profil auto-généré (mm)");

    ADD_PROPERTY_TYPE(
        NSections, (20), "Params",
        App::Prop_None, "Nombre de sections (mode Explicite ThruSections)");

    // ── Options ──────────────────────────────────────────────────────────────
    ADD_PROPERTY_TYPE(
        MakeSolid, (false), "Build",
        App::Prop_None, "Fermer les extrémités pour obtenir un solide");

    ADD_PROPERTY_TYPE(
        UseContactMode, (false), "Build",
        App::Prop_None,
        "Activer BRepFill_ContactOnSurface (la spine doit être sur la surface)");
}

// ─────────────────────────────────────────────────────────────────────────────
//  mustExecute
// ─────────────────────────────────────────────────────────────────────────────

short FeatureAdvSurface::mustExecute() const
{
    if (SurfaceMode.isTouched()   ||
        RuledSubMode.isTouched()  ||
        Spine.isTouched()         ||
        RefSurface.isTouched()    ||
        Profile.isTouched()       ||
        Curve2.isTouched()        ||
        Direction.isTouched()     ||
        Offset.isTouched()        ||
        ProfileLength.isTouched() ||
        NSections.isTouched()     ||
        MakeSolid.isTouched()     ||
        UseContactMode.isTouched())
        return 1;

    return Part::Feature::mustExecute();
}

// ─────────────────────────────────────────────────────────────────────────────
//  execute — recompute
// ─────────────────────────────────────────────────────────────────────────────

App::DocumentObjectExecReturn* FeatureAdvSurface::execute()
{
    try {
        TopoDS_Shape result;

        const int mode = SurfaceMode.getValue();

        if (mode == 0) {          // Explicite
            result = buildExplicit();
        }
        else if (mode == 1) {     // Réglée
            result = buildRuled();
        }
        else {
            return new App::DocumentObjectExecReturn("Mode inconnu");
        }

        if (result.IsNull())
            return new App::DocumentObjectExecReturn(
                "La construction géométrique a échoué (résultat Null)");

        // Validation topologique rapide
        BRepCheck_Analyzer analyzer(result, Standard_False);
        if (!analyzer.IsValid())
            Base::Console().Warning(
                "[AdvSurface] Shape produit invalide selon BRepCheck_Analyzer\n");

        Shape.setValue(result);
        return App::DocumentObject::StdReturn;
    }
    catch (const Standard_Failure& ex) {
        return new App::DocumentObjectExecReturn(ex.GetMessageString());
    }
    catch (const Base::Exception& ex) {
        return new App::DocumentObjectExecReturn(ex.what());
    }
    catch (const std::exception& ex) {
        return new App::DocumentObjectExecReturn(ex.what());
    }
    catch (...) {
        return new App::DocumentObjectExecReturn("Exception inconnue dans FeatureAdvSurface");
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  buildExplicit
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Shape FeatureAdvSurface::buildExplicit()
{
    SurfaceBuilderExplicit::Inputs inp;
    inp.spine         = shapeFromLinkSub(Spine);
    inp.refSurface    = shapeFromLinkSub(RefSurface);
    inp.profile       = shapeFromLinkSub(Profile);
    inp.nSections     = std::max(2, NSections.getValue());
    inp.profileLength = std::max(0.1, static_cast<double>(ProfileLength.getValue()));
    inp.makeSolid     = MakeSolid.getValue();
    inp.ruled         = false;

    inp.strategy = UseContactMode.getValue()
        ? SurfaceBuilderExplicit::Strategy::PIPE_SHELL
        : SurfaceBuilderExplicit::Strategy::AUTO;

    return SurfaceBuilderExplicit::build(inp);
}

// ─────────────────────────────────────────────────────────────────────────────
//  buildRuled
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Shape FeatureAdvSurface::buildRuled()
{
    SurfaceBuilderRuled::Inputs inp;
    inp.curve1     = shapeFromLinkSub(Spine);
    inp.curve2     = shapeFromLinkSub(Curve2);
    inp.refSurface = shapeFromLinkSub(RefSurface);
    inp.makeSolid  = MakeSolid.getValue();

    // Direction et offset (mode Courbe+Offset)
    const Base::Vector3d dir = Direction.getValue();
    if (dir.Length() > 1e-10) {
        inp.direction = gp_Dir(dir.x, dir.y, dir.z);
    }
    else {
        inp.direction = gp_Dir(0, 0, 1);
    }
    inp.offset = std::max(0.1, static_cast<double>(Offset.getValue()));

    // Sous-mode
    switch (RuledSubMode.getValue()) {
    case 0: inp.mode = SurfaceBuilderRuled::Mode::TWO_CURVES;            break;
    case 1: inp.mode = SurfaceBuilderRuled::Mode::CURVE_AND_REF_SURFACE; break;
    case 2: inp.mode = SurfaceBuilderRuled::Mode::CURVE_AND_TRANSLATED;  break;
    default:inp.mode = SurfaceBuilderRuled::Mode::TWO_CURVES;            break;
    }

    return SurfaceBuilderRuled::build(inp);
}

// ─────────────────────────────────────────────────────────────────────────────
//  shapeFromLinkSub — extrait un TopoDS_Shape depuis PropertyLinkSub
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Shape FeatureAdvSurface::shapeFromLinkSub(const App::PropertyLinkSub& prop)
{
    // App::PropertyLinkSub::getValue() → App::DocumentObject*
    // App::PropertyLinkSub::getSubValues() → std::vector<std::string>

    App::DocumentObject* obj = prop.getValue();
    if (!obj)
        return TopoDS_Shape();

    // Vérifier que l'objet possède une Shape (Part::Feature ou compatibles)
    auto* partFeature = dynamic_cast<Part::Feature*>(obj);
    if (!partFeature)
        return TopoDS_Shape();

    const Part::TopoShape& topoShape = partFeature->Shape.getShape();
    const std::vector<std::string>& subs = prop.getSubValues();

    if (subs.empty() || subs.front().empty())
        return topoShape.getShape();

    try {
        return topoShape.getSubShape(subs.front().c_str());
    }
    catch (...) {
        // Sous-nom invalide : retourne la shape complète
        return topoShape.getShape();
    }
}
