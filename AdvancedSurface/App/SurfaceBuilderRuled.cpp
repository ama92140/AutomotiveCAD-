// SPDX-License-Identifier: LGPL-2.1-or-later
// src/Mod/AdvancedSurface/App/SurfaceBuilderRuled.cpp
// ─────────────────────────────────────────────────────────────────────────────
//  Implémentation : surface réglée.
//
//  Dépendances OCCT :
//   BRepFill_Generator             — surface réglée entre deux wires
//   BRepOffsetAPI_NormalProjection — projection d'une courbe sur une surface
//   BRepBuilderAPI_MakeWire/Edge   — construction topologique
//   BRepBuilderAPI_Transform       — translation du wire (mode translated)
//   TopExp_Explorer                — exploration topologique
// ─────────────────────────────────────────────────────────────────────────────

#include "PreCompiled.h"
#include "SurfaceBuilderRuled.h"

// ── OCCT topology ────────────────────────────────────────────────────────────
#include <BRep_Builder.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeWire.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <BRepFill_Generator.hxx>
#include <BRepOffsetAPI_NormalProjection.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Shell.hxx>
#include <TopoDS_Wire.hxx>
#include <TopAbs_ShapeEnum.hxx>

// ── OCCT geometry ────────────────────────────────────────────────────────────
#include <gp_Trsf.hxx>
#include <gp_Vec.hxx>

// ── FreeCAD ──────────────────────────────────────────────────────────────────
#include <Base/Console.h>
#include <Base/Exception.h>

using namespace AdvancedSurface;

// ─────────────────────────────────────────────────────────────────────────────
//  SurfaceBuilderRuled::build  — point d'entrée public
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Shape SurfaceBuilderRuled::build(const Inputs& inputs)
{
    if (inputs.curve1.IsNull()) {
        Base::Console().Warning("SurfaceBuilderRuled: curve1 Null\n");
        return TopoDS_Shape();
    }

    switch (inputs.mode) {

    case Mode::TWO_CURVES:
        if (inputs.curve2.IsNull()) {
            Base::Console().Warning("SurfaceBuilderRuled: curve2 Null pour mode TWO_CURVES\n");
            return TopoDS_Shape();
        }
        return buildFromTwoCurves(inputs.curve1, inputs.curve2);

    case Mode::CURVE_AND_REF_SURFACE:
        if (inputs.refSurface.IsNull()) {
            Base::Console().Warning(
                "SurfaceBuilderRuled: refSurface Null pour mode CURVE_AND_REF_SURFACE\n");
            return TopoDS_Shape();
        }
        return buildFromCurveAndSurface(inputs.curve1, inputs.refSurface);

    case Mode::CURVE_AND_TRANSLATED:
        return buildFromCurveAndTranslation(inputs.curve1,
                                            inputs.direction,
                                            inputs.offset);
    }

    return TopoDS_Shape();
}

// ─────────────────────────────────────────────────────────────────────────────
//  Mode TWO_CURVES
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Shape SurfaceBuilderRuled::buildFromTwoCurves(
    const TopoDS_Shape& c1,
    const TopoDS_Shape& c2)
{
    try {
        TopoDS_Wire w1 = toWire(c1);
        TopoDS_Wire w2 = toWire(c2);

        if (w1.IsNull() || w2.IsNull()) {
            Base::Console().Warning(
                "SurfaceBuilderRuled::buildFromTwoCurves: impossible de convertir en Wire\n");
            return TopoDS_Shape();
        }

        return ruledShell(w1, w2);
    }
    catch (const Standard_Failure& ex) {
        Base::Console().Warning(
            "SurfaceBuilderRuled::buildFromTwoCurves: %s\n", ex.GetMessageString());
        return TopoDS_Shape();
    }
    catch (...) {
        Base::Console().Warning("SurfaceBuilderRuled::buildFromTwoCurves: exception inconnue\n");
        return TopoDS_Shape();
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  Mode CURVE_AND_REF_SURFACE
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Shape SurfaceBuilderRuled::buildFromCurveAndSurface(
    const TopoDS_Shape& curve,
    const TopoDS_Shape& surface)
{
    try {
        // Projection de la courbe sur la surface le long des normales
        TopoDS_Shape projected = projectOnSurface(curve, surface);

        if (projected.IsNull()) {
            Base::Console().Warning(
                "SurfaceBuilderRuled::buildFromCurveAndSurface: projection échouée\n");
            return TopoDS_Shape();
        }

        TopoDS_Wire w1 = toWire(curve);
        TopoDS_Wire w2 = toWire(projected);

        if (w1.IsNull() || w2.IsNull()) {
            Base::Console().Warning(
                "SurfaceBuilderRuled::buildFromCurveAndSurface: Wire invalide\n");
            return TopoDS_Shape();
        }

        return ruledShell(w1, w2);
    }
    catch (const Standard_Failure& ex) {
        Base::Console().Warning(
            "SurfaceBuilderRuled::buildFromCurveAndSurface: %s\n",
            ex.GetMessageString());
        return TopoDS_Shape();
    }
    catch (...) {
        Base::Console().Warning(
            "SurfaceBuilderRuled::buildFromCurveAndSurface: exception inconnue\n");
        return TopoDS_Shape();
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  Mode CURVE_AND_TRANSLATED
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Shape SurfaceBuilderRuled::buildFromCurveAndTranslation(
    const TopoDS_Shape& curve,
    const gp_Dir&       direction,
    double              offset)
{
    try {
        // Translation du wire
        gp_Trsf trsf;
        trsf.SetTranslation(
            gp_Vec(direction.X() * offset,
                   direction.Y() * offset,
                   direction.Z() * offset));

        BRepBuilderAPI_Transform xform(curve, trsf, Standard_True /*copy*/);
        TopoDS_Shape translated = xform.Shape();

        TopoDS_Wire w1 = toWire(curve);
        TopoDS_Wire w2 = toWire(translated);

        if (w1.IsNull() || w2.IsNull()) {
            Base::Console().Warning(
                "SurfaceBuilderRuled::buildFromCurveAndTranslation: Wire invalide\n");
            return TopoDS_Shape();
        }

        return ruledShell(w1, w2);
    }
    catch (const Standard_Failure& ex) {
        Base::Console().Warning(
            "SurfaceBuilderRuled::buildFromCurveAndTranslation: %s\n",
            ex.GetMessageString());
        return TopoDS_Shape();
    }
    catch (...) {
        Base::Console().Warning(
            "SurfaceBuilderRuled::buildFromCurveAndTranslation: exception inconnue\n");
        return TopoDS_Shape();
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  projectOnSurface — BRepOffsetAPI_NormalProjection
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Shape SurfaceBuilderRuled::projectOnSurface(
    const TopoDS_Shape& curve,
    const TopoDS_Shape& surface)
{
    try {
        BRepOffsetAPI_NormalProjection proj(surface);
        proj.Add(curve);
        proj.SetLimit(Standard_True);   // projeter uniquement la partie visible
        proj.SetMaxDistance(1e10);      // pas de limite de distance
        proj.SetParams(1e-3, 1e-3,      // tolérance (angle, distance)
                       GeomAbs_C1,       // continuité demandée
                       14, 16);          // degré BSpline (degrés min/max)
        proj.Build();

        if (!proj.IsDone()) {
            Base::Console().Warning("projectOnSurface: NormalProjection IsDone=false\n");
            return TopoDS_Shape();
        }

        TopoDS_Shape result = proj.Projection();
        if (result.IsNull())
            Base::Console().Warning("projectOnSurface: projection Null\n");

        return result;
    }
    catch (const Standard_Failure& ex) {
        Base::Console().Warning("projectOnSurface: %s\n", ex.GetMessageString());
        return TopoDS_Shape();
    }
    catch (...) {
        Base::Console().Warning("projectOnSurface: exception inconnue\n");
        return TopoDS_Shape();
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  ruledShell — BRepFill_Generator entre deux wires
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Shape SurfaceBuilderRuled::ruledShell(
    const TopoDS_Wire& w1,
    const TopoDS_Wire& w2)
{
    try {
        BRepFill_Generator gen;
        gen.AddWire(w1);
        gen.AddWire(w2);
        gen.Perform();

        TopoDS_Shell shell = gen.Shell();
        if (shell.IsNull()) {
            Base::Console().Warning("ruledShell: BRepFill_Generator a produit un shell Null\n");
            return TopoDS_Shape();
        }

        return shell;
    }
    catch (const Standard_Failure& ex) {
        Base::Console().Warning("ruledShell: %s\n", ex.GetMessageString());
        return TopoDS_Shape();
    }
    catch (...) {
        Base::Console().Warning("ruledShell: exception inconnue\n");
        return TopoDS_Shape();
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  toWire — Edge ou Wire → Wire
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Wire SurfaceBuilderRuled::toWire(const TopoDS_Shape& shape)
{
    if (shape.IsNull())
        return TopoDS_Wire();

    if (shape.ShapeType() == TopAbs_WIRE)
        return TopoDS::Wire(shape);

    if (shape.ShapeType() == TopAbs_EDGE) {
        try {
            BRepBuilderAPI_MakeWire mw(TopoDS::Edge(shape));
            if (mw.IsDone())
                return mw.Wire();
        }
        catch (...) {}
        return TopoDS_Wire();
    }

    // Compound ou autre : cherche le premier Wire, sinon la première Edge
    for (TopExp_Explorer ex(shape, TopAbs_WIRE); ex.More(); ex.Next())
        return TopoDS::Wire(ex.Current());

    for (TopExp_Explorer ex(shape, TopAbs_EDGE); ex.More(); ex.Next()) {
        try {
            BRepBuilderAPI_MakeWire mw(TopoDS::Edge(ex.Current()));
            if (mw.IsDone())
                return mw.Wire();
        }
        catch (...) {}
    }

    return TopoDS_Wire();
}
