// SPDX-License-Identifier: LGPL-2.1-or-later
// src/Mod/AdvancedSurface/App/SurfaceBuilderExplicit.cpp
// ─────────────────────────────────────────────────────────────────────────────
//  Implémentation : surface explicite (spine + surface de référence).
//
//  Dépendances OCCT utilisées :
//   BRepAdaptor_Curve          — paramétrage de la spine
//   GeomAPI_ProjectPointOnSurf — projection de la spine sur la surface de réf.
//   BRep_Tool                  — extraction de la géométrie
//   BRepBuilderAPI_MakeEdge/Wire — construction d'arêtes et wires
//   BRepBuilderAPI_Transform   — placement du profil
//   BRepOffsetAPI_ThruSections — lissage par sections
//   BRepOffsetAPI_MakePipeShell — sweep OCCT avec mode contact surface
//   TopExp_Explorer            — exploration topologique
// ─────────────────────────────────────────────────────────────────────────────

#include "PreCompiled.h"
#include "SurfaceBuilderExplicit.h"

// ── OCCT topology ────────────────────────────────────────────────────────────
#include <BRep_Builder.hxx>
#include <BRep_Tool.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeWire.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <BRepOffsetAPI_MakePipeShell.hxx>
#include <BRepOffsetAPI_ThruSections.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Wire.hxx>
#include <TopoDS_Face.hxx>
#include <TopAbs_ShapeEnum.hxx>

// ── OCCT geometry ────────────────────────────────────────────────────────────
#include <GC_MakeSegment.hxx>
#include <Geom_TrimmedCurve.hxx>
#include <GeomAPI_ProjectPointOnSurf.hxx>
#include <GeomLProp_SLProps.hxx>
#include <gp_Ax3.hxx>
#include <gp_Dir.hxx>
#include <gp_Pnt.hxx>
#include <gp_Trsf.hxx>
#include <gp_Vec.hxx>

// ── OCCT fill ────────────────────────────────────────────────────────────────
#include <BRepFill.hxx>

// ── FreeCAD ──────────────────────────────────────────────────────────────────
#include <Base/Console.h>
#include <Base/Exception.h>

#include <cmath>
#include <stdexcept>

using namespace AdvancedSurface;

// ─────────────────────────────────────────────────────────────────────────────
//  Utilitaires internes (non membres)
// ─────────────────────────────────────────────────────────────────────────────

namespace {

/// Normalise un vecteur ; renvoie false si le vecteur est quasi-nul.
bool safeNormalize(gp_Vec& v, double tol = 1e-12)
{
    double m = v.Magnitude();
    if (m < tol)
        return false;
    v /= m;
    return true;
}

/// Orthogonalise `a` par rapport à `b` (b déjà normalisé).
gp_Vec ortho(const gp_Vec& a, const gp_Vec& b)
{
    return a - b * a.Dot(b);
}

} // anonymous namespace

// ─────────────────────────────────────────────────────────────────────────────
//  SurfaceBuilderExplicit::build  — point d'entrée public
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Shape SurfaceBuilderExplicit::build(const Inputs& inputs)
{
    if (inputs.spine.IsNull()) {
        Base::Console().Warning("SurfaceBuilderExplicit: spine Null\n");
        return TopoDS_Shape();
    }
    if (inputs.refSurface.IsNull()) {
        Base::Console().Warning("SurfaceBuilderExplicit: refSurface Null\n");
        return TopoDS_Shape();
    }

    // ── Stratégie AUTO : essai PipeShell puis repli ThruSections ────────────
    if (inputs.strategy == Strategy::AUTO || inputs.strategy == Strategy::PIPE_SHELL) {
        TopoDS_Shape result = buildViaPipeShell(inputs);
        if (!result.IsNull())
            return result;
        if (inputs.strategy == Strategy::PIPE_SHELL) {
            Base::Console().Warning(
                "SurfaceBuilderExplicit: PipeShell échoué, pas de repli demandé\n");
            return TopoDS_Shape();
        }
        Base::Console().Message(
            "SurfaceBuilderExplicit: PipeShell échoué, repli ThruSections\n");
    }

    return buildViaThruSections(inputs);
}

// ─────────────────────────────────────────────────────────────────────────────
//  Stratégie 1 : BRepOffsetAPI_MakePipeShell + BRepFill_ContactOnSurface
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Shape SurfaceBuilderExplicit::buildViaPipeShell(const Inputs& inp)
{
    try {
        TopoDS_Wire spineWire = toWire(inp.spine);
        if (spineWire.IsNull())
            return TopoDS_Shape();

        // Le profil doit exister — on ne peut pas l'auto-générer en mode PipeShell
        // sans une position de référence.
        if (inp.profile.IsNull())
            return TopoDS_Shape(); // repli vers ThruSections

        TopoDS_Wire profileWire = toWire(inp.profile);
        if (profileWire.IsNull())
            return TopoDS_Shape();

        BRepOffsetAPI_MakePipeShell builder(spineWire);

        // Mode : profil orienté selon le contact avec la surface de référence.
        // La spine doit être approximativement sur la surface de référence.
        builder.SetMode(
            inp.refSurface,
            /*CurvilinearEquivalence=*/Standard_True,
            BRepFill_ContactOnSurface);

        builder.Add(profileWire);
        builder.Build();

        if (!builder.IsDone()) {
            Base::Console().Warning(
                "SurfaceBuilderExplicit::buildViaPipeShell: Build échoué\n");
            return TopoDS_Shape();
        }

        if (inp.makeSolid) {
            builder.MakeSolid();
        }

        return builder.Shape();
    }
    catch (const Standard_Failure& ex) {
        Base::Console().Warning(
            "SurfaceBuilderExplicit::buildViaPipeShell: %s\n", ex.GetMessageString());
        return TopoDS_Shape();
    }
    catch (...) {
        Base::Console().Warning("SurfaceBuilderExplicit::buildViaPipeShell: exception inconnue\n");
        return TopoDS_Shape();
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  Stratégie 2 : sections manuelles + ThruSections
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Shape SurfaceBuilderExplicit::buildViaThruSections(const Inputs& inp)
{
    try {
        // ── Extraction de la surface de référence ────────────────────────────
        TopoDS_Face refFace = firstFace(inp.refSurface);
        if (refFace.IsNull()) {
            Base::Console().Warning(
                "SurfaceBuilderExplicit: pas de face dans refSurface\n");
            return TopoDS_Shape();
        }
        Handle(Geom_Surface) hSurf = BRep_Tool::Surface(refFace);
        if (hSurf.IsNull()) {
            Base::Console().Warning(
                "SurfaceBuilderExplicit: impossible d'extraire Geom_Surface\n");
            return TopoDS_Shape();
        }

        // ── Spine → adaptateur de courbe ─────────────────────────────────────
        TopoDS_Wire spineWire = toWire(inp.spine);
        if (spineWire.IsNull()) {
            Base::Console().Warning(
                "SurfaceBuilderExplicit: impossible de convertir spine en Wire\n");
            return TopoDS_Shape();
        }

        // On utilise la première arête de la spine pour l'adaptation.
        // Pour des wires multi-arêtes, une consolidation BSpline serait préférable ;
        // ici on prend la première arête (cas le plus courant en automobile).
        TopoDS_Edge spineEdge;
        for (TopExp_Explorer ex(spineWire, TopAbs_EDGE); ex.More(); ex.Next()) {
            spineEdge = TopoDS::Edge(ex.Current());
            break;
        }
        if (spineEdge.IsNull()) {
            Base::Console().Warning("SurfaceBuilderExplicit: spine sans arête\n");
            return TopoDS_Shape();
        }

        BRepAdaptor_Curve adaptCurve(spineEdge);
        const double u0 = adaptCurve.FirstParameter();
        const double u1 = adaptCurve.LastParameter();
        const int    N  = std::max(2, inp.nSections);

        // ── Lissage ThruSections ──────────────────────────────────────────────
        BRepOffsetAPI_ThruSections thru(inp.makeSolid, inp.ruled);
        thru.SetSmoothing(Standard_True);
        thru.SetMaxDegree(5);

        int validSections = 0;

        for (int i = 0; i <= N; ++i) {
            // Paramètre normalisé sur la spine
            const double t = u0 + (u1 - u0) * static_cast<double>(i) / N;

            // Point et tangente sur la spine
            gp_Pnt P;
            gp_Vec dC;
            adaptCurve.D1(t, P, dC);

            // Tangente nulle → section ignorée
            if (!safeNormalize(dC))
                continue;

            // ── Projection de P sur la surface de référence ──────────────────
            gp_Vec N_surf;
            if (!projectAndGetNormal(hSurf, P, N_surf)) {
                // Si projection échoue, utiliser la normale globale Z comme repli
                N_surf = gp_Vec(0, 0, 1);
            }

            // ── Repère local : X=tangente, Z=normale surface, Y=Z×X ──────────
            // On orthogonalise la tangente par rapport à la normale
            gp_Vec tangent = ortho(dC, N_surf);
            if (!safeNormalize(tangent))
                tangent = dC; // en cas de tangente parallèle à la normale

            // ── Section : profil positionné en P ─────────────────────────────
            TopoDS_Wire section = positionProfile(
                inp.profile,
                P,
                gp_Dir(tangent),
                gp_Dir(N_surf),
                inp.profileLength);

            if (!section.IsNull()) {
                thru.AddWire(section);
                ++validSections;
            }
        }

        if (validSections < 2) {
            Base::Console().Warning(
                "SurfaceBuilderExplicit: seulement %d sections valides (minimum 2)\n",
                validSections);
            return TopoDS_Shape();
        }

        thru.Build();

        if (!thru.IsDone()) {
            Base::Console().Warning("SurfaceBuilderExplicit: ThruSections échoué\n");
            return TopoDS_Shape();
        }

        return thru.Shape();
    }
    catch (const Standard_Failure& ex) {
        Base::Console().Warning(
            "SurfaceBuilderExplicit::buildViaThruSections: %s\n",
            ex.GetMessageString());
        return TopoDS_Shape();
    }
    catch (...) {
        Base::Console().Warning(
            "SurfaceBuilderExplicit::buildViaThruSections: exception inconnue\n");
        return TopoDS_Shape();
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  positionProfile — place un profil en P dans le repère (tangent, binormal, normal)
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Wire SurfaceBuilderExplicit::positionProfile(
    const TopoDS_Shape& profile,
    const gp_Pnt&       P,
    const gp_Dir&       tangent,
    const gp_Dir&       normal,
    double              length)
{
    // Profil absent → segment auto dans la direction de la normale
    if (profile.IsNull())
        return makeSegmentWire(P, normal, length);

    // ── Repère cible ─────────────────────────────────────────────────────────
    //  X = tangent   (direction le long de la spine)
    //  Z = normal    (normale à la surface de référence)
    //  Y = Z × X     (binormale)
    gp_Dir X = tangent;
    gp_Dir Z = normal;

    // Orthogonaliser X par rapport à Z (précaution)
    gp_Vec Xv = ortho(gp_Vec(X.X(), X.Y(), X.Z()),
                      gp_Vec(Z.X(), Z.Y(), Z.Z()));
    if (Xv.Magnitude() < 1e-10) {
        // Cas dégénéré : tangent parallèle à la normale
        // On prend un vecteur perpendiculaire arbitraire
        gp_Vec ref = (std::abs(Z.X()) < 0.9) ? gp_Vec(1, 0, 0) : gp_Vec(0, 1, 0);
        Xv = gp_Vec(Z.X(), Z.Y(), Z.Z()).Crossed(ref);
    }
    Xv.Normalize();
    X = gp_Dir(Xv);

    gp_Vec Yv = gp_Vec(Z.X(), Z.Y(), Z.Z()).Crossed(gp_Vec(X.X(), X.Y(), X.Z()));
    if (Yv.Magnitude() < 1e-10)
        return TopoDS_Wire(); // repère dégénéré
    Yv.Normalize();
    gp_Dir Y(Yv);

    // ── Matrice de placement : [X | Y | Z | P] ───────────────────────────────
    //
    //  Transforme un point local (lx, ly, lz) en global :
    //    global = P + lx*X + ly*Y + lz*Z
    //
    //  Matrice homogène 3×4 :
    //    [ X.x  Y.x  Z.x  P.x ]
    //    [ X.y  Y.y  Z.y  P.y ]
    //    [ X.z  Y.z  Z.z  P.z ]
    //
    gp_Trsf trsf;
    trsf.SetValues(
        X.X(), Y.X(), Z.X(), P.X(),
        X.Y(), Y.Y(), Z.Y(), P.Y(),
        X.Z(), Y.Z(), Z.Z(), P.Z());

    try {
        BRepBuilderAPI_Transform xform(profile, trsf, Standard_True /*copy*/);
        TopoDS_Shape placed = xform.Shape();

        // Convertir en wire
        return toWire(placed);
    }
    catch (const Standard_Failure& ex) {
        Base::Console().Warning("positionProfile: transform échoué: %s\n",
                                ex.GetMessageString());
        return TopoDS_Wire();
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  makeSegmentWire — segment de longueur `length` centré en P le long de `dir`
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Wire SurfaceBuilderExplicit::makeSegmentWire(
    const gp_Pnt& P,
    const gp_Dir& dir,
    double        length)
{
    try {
        const double half = length * 0.5;
        gp_Vec d(dir.X(), dir.Y(), dir.Z());
        gp_Pnt p0(P.X() - d.X() * half,
                  P.Y() - d.Y() * half,
                  P.Z() - d.Z() * half);
        gp_Pnt p1(P.X() + d.X() * half,
                  P.Y() + d.Y() * half,
                  P.Z() + d.Z() * half);

        Handle(Geom_TrimmedCurve) seg = GC_MakeSegment(p0, p1);
        BRepBuilderAPI_MakeEdge makeEdge(seg);
        if (!makeEdge.IsDone())
            return TopoDS_Wire();

        BRepBuilderAPI_MakeWire makeWire(makeEdge.Edge());
        if (!makeWire.IsDone())
            return TopoDS_Wire();

        return makeWire.Wire();
    }
    catch (const Standard_Failure& ex) {
        Base::Console().Warning("makeSegmentWire: %s\n", ex.GetMessageString());
        return TopoDS_Wire();
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  projectAndGetNormal — projette P sur la surface et calcule la normale
// ─────────────────────────────────────────────────────────────────────────────

bool SurfaceBuilderExplicit::projectAndGetNormal(
    const Handle(Geom_Surface)& surf,
    const gp_Pnt&               P,
    gp_Vec&                     N)
{
    try {
        GeomAPI_ProjectPointOnSurf proj(P, surf);
        if (proj.NbPoints() == 0)
            return false;

        Standard_Real u, v;
        proj.LowerDistanceParameters(u, v);

        // Calcul de la normale : dérivées premières, produit vectoriel
        gp_Pnt  Q;
        gp_Vec  d1u, d1v;
        surf->D1(u, v, Q, d1u, d1v);

        N = d1u.Crossed(d1v);
        if (N.Magnitude() < 1e-12)
            return false;

        N.Normalize();
        return true;
    }
    catch (...) {
        return false;
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  firstFace — extrait la première Face d'une shape
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Face SurfaceBuilderExplicit::firstFace(const TopoDS_Shape& shape)
{
    if (shape.ShapeType() == TopAbs_FACE)
        return TopoDS::Face(shape);

    for (TopExp_Explorer ex(shape, TopAbs_FACE); ex.More(); ex.Next())
        return TopoDS::Face(ex.Current());

    return TopoDS_Face();
}

// ─────────────────────────────────────────────────────────────────────────────
//  toWire — convertit Edge ou Wire en Wire
// ─────────────────────────────────────────────────────────────────────────────

TopoDS_Wire SurfaceBuilderExplicit::toWire(const TopoDS_Shape& shape)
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

    // Cherche le premier Wire dans la shape
    for (TopExp_Explorer ex(shape, TopAbs_WIRE); ex.More(); ex.Next())
        return TopoDS::Wire(ex.Current());

    // Cherche la première Edge et l'emballe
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
