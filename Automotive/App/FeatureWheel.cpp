// src/Mod/Automotive/App/FeatureWheel.cpp
// ─────────────────────────────────────────────────────────────────────────────
//  Géométrie roue avec OCCT :
//   - Jante : cylindre creux (BRepPrimAPI_MakeCylinder + cut)
//   - Pneumatique : tore (BRepPrimAPI_MakeTorus)
//   - Application du carrossage par rotation (gp_Ax1)
//   - Application du placement (Placement FreeCAD)
// ─────────────────────────────────────────────────────────────────────────────

#include "PreCompiled.h"
#include "FeatureWheel.h"

// OCCT — géométrie
#include <BRep_Builder.hxx>
#include <BRepAlgoAPI_Cut.hxx>
#include <BRepAlgoAPI_Fuse.hxx>
#include <BRepBuilderAPI_GTransform.hxx>
#include <BRepBuilderAPI_Transform.hxx>
#include <BRepPrimAPI_MakeCylinder.hxx>
#include <BRepPrimAPI_MakeTorus.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Shape.hxx>
#include <gp_Ax1.hxx>
#include <gp_Ax2.hxx>
#include <gp_Dir.hxx>
#include <gp_Pnt.hxx>
#include <gp_Trsf.hxx>

// FreeCAD
#include <Base/Console.h>
#include <Base/Exception.h>

#include <cmath>

using namespace Automotive;

PROPERTY_SOURCE(Automotive::FeatureWheel, Part::Feature)

const char* FeatureWheel::PositionEnums[] = {
    "FL", "FR", "RL", "RR", nullptr
};

// ─────────────────────────────────────────────────────────────────────────────
//  Constructeur
// ─────────────────────────────────────────────────────────────────────────────

FeatureWheel::FeatureWheel()
{
    // Pneumatique — 225/45 R17 par défaut
    ADD_PROPERTY_TYPE(TireWidth,   (225),  "Tire", App::Prop_None, "Largeur section (mm)");
    ADD_PROPERTY_TYPE(AspectRatio, (45),   "Tire", App::Prop_None, "Rapport d'aspect (%)");
    ADD_PROPERTY_TYPE(RimDiameter, (17.0), "Tire", App::Prop_None, "Diamètre jante (pouces)");

    // Jante
    ADD_PROPERTY_TYPE(RimWidth, (7.5),  "Rim", App::Prop_None, "Largeur jante (pouces)");
    ADD_PROPERTY_TYPE(Offset,   (35.0), "Rim", App::Prop_None, "Déport ET (mm)");

    // Cinématique
    ADD_PROPERTY_TYPE(Camber,   (-0.5), "Kinematics", App::Prop_None, "Carrossage (°)");
    ADD_PROPERTY_TYPE(Toe,      (0.0),  "Kinematics", App::Prop_None, "Pincement (mm)");
    ADD_PROPERTY_TYPE(Position, (PositionEnums), "Kinematics", App::Prop_None, "Position sur véhicule");

    // Calculées (lecture seule)
    ADD_PROPERTY_TYPE(StaticRadius,         (320.0), "Computed", App::Prop_ReadOnly, "Rayon statique (mm)");
    ADD_PROPERTY_TYPE(LoadedRadius,         (306.0), "Computed", App::Prop_ReadOnly, "Rayon sous charge (mm)");
    ADD_PROPERTY_TYPE(RollingCircumference, (1922.0),"Computed", App::Prop_ReadOnly, "Circonférence roulement (mm)");
    ADD_PROPERTY_TYPE(SectionHeight,        (101.0), "Computed", App::Prop_ReadOnly, "Hauteur flanc (mm)");
}

// ─────────────────────────────────────────────────────────────────────────────

short FeatureWheel::mustExecute() const
{
    if (TireWidth.isTouched() || AspectRatio.isTouched() ||
        RimDiameter.isTouched() || RimWidth.isTouched()  ||
        Offset.isTouched() || Camber.isTouched())
        return 1;
    return Part::Feature::mustExecute();
}

// ─────────────────────────────────────────────────────────────────────────────

App::DocumentObjectExecReturn* FeatureWheel::execute()
{
    try {
        computeDimensions();
        buildGeometry();
    }
    catch (const Standard_Failure& e) {
        return new App::DocumentObjectExecReturn(e.GetMessageString());
    }
    return App::DocumentObject::StdReturn;
}

// ─────────────────────────────────────────────────────────────────────────────
//  computeDimensions() — Calcul ETRTO
// ─────────────────────────────────────────────────────────────────────────────

void FeatureWheel::computeDimensions()
{
    const double w   = TireWidth.getValue();      // mm
    const double ar  = AspectRatio.getValue();    // %
    const double rim = RimDiameter.getValue();    // pouces

    const double sectionH   = w * ar / 100.0;              // hauteur flanc
    const double rimMM      = rim * INCH_MM;
    const double staticR    = rimMM / 2.0 + sectionH;
    const double loadedR    = staticR - sectionH * 0.12;   // écrasement ≈ 12%
    const double rollCirc   = 2.0 * M_PI * loadedR;

    SectionHeight.setValue(sectionH);
    StaticRadius.setValue(staticR);
    LoadedRadius.setValue(loadedR);
    RollingCircumference.setValue(rollCirc);
}

// ─────────────────────────────────────────────────────────────────────────────
//  buildGeometry() — Construction OCCT
//
//  Système de coordonnées local de la roue (avant application Placement) :
//    Plan médian de la roue = plan XZ
//    Axe de rotation       = Y
//    Point de référence    = intersection axe de roue / plan médian jante
// ─────────────────────────────────────────────────────────────────────────────

void FeatureWheel::buildGeometry()
{
    const double w      = TireWidth.getValue();
    const double rimR   = RimDiameter.getValue() * INCH_MM / 2.0;
    const double rimW   = RimWidth.getValue()    * INCH_MM;
    const double sr     = StaticRadius.getValue();
    const double et     = Offset.getValue();            // déport (mm)
    const double camber = Camber.getValue() * M_PI / 180.0; // rad

    // ── Axe de rotation de la roue : Y ──────────────────────────────────────
    // Plan médian jante décalé de ET par rapport au plan de référence
    //   ET > 0 : jante vers l'intérieur du véhicule
    //   Décalage Y du plan médian jante = rimW/2 - ET
    const double yMidRim = rimW / 2.0 - et;

    // ─── 1. JANTE ────────────────────────────────────────────────────────────
    // Cylindre plein extérieur
    gp_Ax2 rimAxis(gp_Pnt(0, -rimW/2.0 + yMidRim, 0), gp_Dir(0, 1, 0));
    BRepPrimAPI_MakeCylinder rimOuter(rimAxis, rimR,        rimW);
    BRepPrimAPI_MakeCylinder rimInner(rimAxis, rimR * 0.85, rimW); // âme jante

    // Moyeu (cylindre central)
    const double hubR = 40.0;  // rayon moyeu (mm)
    BRepPrimAPI_MakeCylinder hub(rimAxis, hubR, rimW);

    // Jante = extérieur - intérieur + moyeu (simplifié)
    BRepAlgoAPI_Cut rimShell(rimOuter.Shape(), rimInner.Shape());

    // Compound jante + moyeu
    BRep_Builder b;
    TopoDS_Compound rimCompound;
    b.MakeCompound(rimCompound);
    if (rimShell.IsDone()) b.Add(rimCompound, rimShell.Shape());
    b.Add(rimCompound, hub.Shape());

    // ─── 2. PNEUMATIQUE (TORE) ───────────────────────────────────────────────
    //  Tore OCCT : centre anneau = origine, axe = Y
    //  R1 = rayon de l'anneau (du centre du tore au centre du tube)
    //  R2 = rayon du tube (= section du flanc ≈ SectionHeight * 0.45)
    const double tireR1 = (rimR + sr) / 2.0;          // rayon central anneau
    const double tireR2 = (sr - rimR) / 2.0;           // rayon tube

    gp_Ax2 tireAxis(gp_Pnt(0, yMidRim, 0), gp_Dir(0, 1, 0));
    BRepPrimAPI_MakeTorus torus(tireAxis, tireR1, tireR2);

    // ─── 3. CARROSSAGE — rotation autour de X ────────────────────────────────
    //  Le carrossage fait tourner l'ensemble roue autour de l'axe X
    //  (intersection plan de roue / plan frontal)
    gp_Trsf camberTrsf;
    camberTrsf.SetRotation(
        gp_Ax1(gp_Pnt(0,0,0), gp_Dir(1,0,0)),   // axe X passant par l'origine
        camber
    );
    BRepBuilderAPI_Transform camberTransform(camberTrsf);

    // Applique le carrossage
    TopoDS_Shape rimFinal, tireFinal;
    camberTransform.Perform(rimCompound, true);
    rimFinal = camberTransform.Shape();

    camberTransform.Perform(torus.Shape(), true);
    tireFinal = camberTransform.Shape();

    // ─── 4. COMPOUND FINAL ───────────────────────────────────────────────────
    TopoDS_Compound wheel;
    b.MakeCompound(wheel);
    b.Add(wheel, rimFinal);
    if (torus.IsDone()) b.Add(wheel, tireFinal);

    // ─── 5. Stockage dans la Shape FreeCAD ───────────────────────────────────
    Shape.setValue(Part::TopoShape(wheel));

    Base::Console().Log(
        "FeatureWheel '%s' [%s] : SR=%.1f LR=%.1f Circ=%.1f mm\n",
        getNameInDocument(),
        Position.getValueAsString(),
        StaticRadius.getValue(),
        LoadedRadius.getValue(),
        RollingCircumference.getValue()
    );
}
