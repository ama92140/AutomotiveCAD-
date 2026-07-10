// src/Mod/Automotive/App/FeatureVehicle.cpp
// ─────────────────────────────────────────────────────────────────────────────
//  Implémentation C++ de l'objet racine AutomotiveVehicle.
//  Géométrie construite avec OCCT (OpenCASCADE Technology).
//
//  Ce que génère execute() :
//   ┌─────────────────────────────────────────────────────────┐
//   │  Gabarit enveloppe (boîte fil-de-fer)                   │
//   │  + Axes de roues FL/FR/RL/RR                            │
//   │  + Plan de symétrie (XZ)                                │
//   │  + Ligne de référence sol (Z=0)                         │
//   │  + Point CdG (si défini)                                │
//   └─────────────────────────────────────────────────────────┘
//
//  Convention ISO 4130 :
//   X+ = Avant,  Y+ = Gauche conducteur,  Z+ = Haut
//   Origine = centre essieu arrière, au sol
// ─────────────────────────────────────────────────────────────────────────────

#include "PreCompiled.h"
#include "FeatureVehicle.h"

// OCCT
#include <BRep_Builder.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeWire.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRepPrimAPI_MakeSphere.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Shape.hxx>
#include <TopoDS.hxx>
#include <gp_Pnt.hxx>
#include <gp_Vec.hxx>
#include <gp_Dir.hxx>
#include <gp_Ax2.hxx>
#include <GC_MakeLine.hxx>
#include <Geom_Line.hxx>
#include <GeomAPI_PointsToBSpline.hxx>
#include <TColgp_Array1OfPnt.hxx>
#include <BRepBuilderAPI_MakePolygon.hxx>

// FreeCAD Part (accès TopoShape)
#include <Mod/Part/App/TopoShape.h>
#include <Mod/Part/App/PartFeature.h>

// Base
#include <Base/Console.h>
#include <Base/Exception.h>

using namespace Automotive;

// ─────────────────────────────────────────────────────────────────────────────
//  Enregistrement du type (macro FreeCAD)
// ─────────────────────────────────────────────────────────────────────────────

PROPERTY_SOURCE(Automotive::FeatureVehicle, App::DocumentObjectGroup)

// Enums statiques
const char* FeatureVehicle::BodyStyleEnums[] = {
    "Berline", "SUV", "Break", "Cabriolet", "Coupé",
    "Utilitaire", "Camion", "Moto", nullptr
};

const char* FeatureVehicle::PowertrainTypeEnums[] = {
    "ICE", "BEV", "HEV", "PHEV", "FCEV", nullptr
};


// ─────────────────────────────────────────────────────────────────────────────
//  Constructeur
// ─────────────────────────────────────────────────────────────────────────────

FeatureVehicle::FeatureVehicle()
{
    // ── Identification ────────────────────────────────────────────────────────
    ADD_PROPERTY_TYPE(VehicleName,  ("New Vehicle"),  "Identification", App::Prop_None, "Nom du projet");
    ADD_PROPERTY_TYPE(Manufacturer, (""),             "Identification", App::Prop_None, "Constructeur");
    ADD_PROPERTY_TYPE(Program,      (""),             "Identification", App::Prop_None, "Programme / Plateforme");
    ADD_PROPERTY_TYPE(ModelYear,    ("2025"),         "Identification", App::Prop_None, "Année modèle");
    ADD_PROPERTY_TYPE(BodyStyle,    (BodyStyleEnums), "Identification", App::Prop_None, "Type de carrosserie");

    // ── Géométrie globale ─────────────────────────────────────────────────────
    ADD_PROPERTY_TYPE(Wheelbase,      (2700.0), "Geometry", App::Prop_None, "Empattement (mm)");
    ADD_PROPERTY_TYPE(TrackFront,     (1540.0), "Geometry", App::Prop_None, "Voie avant (mm)");
    ADD_PROPERTY_TYPE(TrackRear,      (1520.0), "Geometry", App::Prop_None, "Voie arrière (mm)");
    ADD_PROPERTY_TYPE(OverallLength,  (4500.0), "Geometry", App::Prop_None, "Longueur HT (mm)");
    ADD_PROPERTY_TYPE(OverallWidth,   (1850.0), "Geometry", App::Prop_None, "Largeur HT (mm)");
    ADD_PROPERTY_TYPE(OverallHeight,  (1450.0), "Geometry", App::Prop_None, "Hauteur HT (mm)");
    ADD_PROPERTY_TYPE(FrontOverhang,  (900.0),  "Geometry", App::Prop_None, "Porte-à-faux avant (mm)");
    ADD_PROPERTY_TYPE(RearOverhang,   (900.0),  "Geometry", App::Prop_None, "Porte-à-faux arrière (mm)");

    // ── Masse ─────────────────────────────────────────────────────────────────
    ADD_PROPERTY_TYPE(CurbWeight,      (1400.0),                       "Mass", App::Prop_None, "Masse à vide (kg)");
    ADD_PROPERTY_TYPE(GrossWeight,     (1900.0),                       "Mass", App::Prop_None, "PTAC (kg)");
    ADD_PROPERTY_TYPE(CenterOfGravity, (Base::Vector3f(1350,0,520)),   "Mass", App::Prop_None, "Centre de gravité (mm)");
    ADD_PROPERTY_TYPE(FrontAxleLoad,   (58.0),                         "Mass", App::Prop_None, "Charge essieu avant (%)");

    // ── Powertrain ────────────────────────────────────────────────────────────
    ADD_PROPERTY_TYPE(PowertrainType, (PowertrainTypeEnums), "Powertrain", App::Prop_None, "Type groupe motopropulseur");
    ADD_PROPERTY_TYPE(MaxPower,       (110.0),               "Powertrain", App::Prop_None, "Puissance max (kW)");
    ADD_PROPERTY_TYPE(MaxTorque,      (250.0),               "Powertrain", App::Prop_None, "Couple max (Nm)");
}


// ─────────────────────────────────────────────────────────────────────────────
//  mustExecute : FreeCAD appelle execute() si retourne != 0
// ─────────────────────────────────────────────────────────────────────────────

short FeatureVehicle::mustExecute() const
{
    if (Wheelbase.isTouched()     || TrackFront.isTouched()  ||
        TrackRear.isTouched()     || OverallLength.isTouched() ||
        OverallWidth.isTouched()  || OverallHeight.isTouched() ||
        FrontOverhang.isTouched() || RearOverhang.isTouched()  ||
        CenterOfGravity.isTouched())
        return 1;

    return App::DocumentObjectGroup::mustExecute();
}


// ─────────────────────────────────────────────────────────────────────────────
//  execute() — Reconstruction de la géométrie OCCT
// ─────────────────────────────────────────────────────────────────────────────

App::DocumentObjectExecReturn* FeatureVehicle::execute()
{
    try {
        buildWireframe();
    }
    catch (const Standard_Failure& e) {
        return new App::DocumentObjectExecReturn(e.GetMessageString());
    }
    catch (const Base::Exception& e) {
        return new App::DocumentObjectExecReturn(e.what());
    }

    return App::DocumentObject::StdReturn;
}


// ─────────────────────────────────────────────────────────────────────────────
//  buildWireframe() — Construction OCCT détaillée
// ─────────────────────────────────────────────────────────────────────────────

void FeatureVehicle::buildWireframe()
{
    // ── Lecture des cotes ─────────────────────────────────────────────────────
    const double WB  = Wheelbase.getValue();       // empattement
    const double TF  = TrackFront.getValue() / 2.0;  // demi-voie avant
    const double TR  = TrackRear.getValue()  / 2.0;  // demi-voie arrière
    const double L   = OverallLength.getValue();
    const double W   = OverallWidth.getValue()  / 2.0; // demi-largeur
    const double H   = OverallHeight.getValue();
    const double FO  = FrontOverhang.getValue();   // porte-à-faux avant

    // Origine ISO 4130 : centre essieu arrière, au sol
    // X+ = avant, Y+ = gauche, Z+ = haut
    // Porte-à-faux arrière = L - WB - FO
    const double RO  = L - WB - FO;               // porte-à-faux arrière

    // ── Collecteur de shapes ──────────────────────────────────────────────────
    BRep_Builder builder;
    TopoDS_Compound compound;
    builder.MakeCompound(compound);

    auto addShape = [&](const TopoDS_Shape& s) {
        if (!s.IsNull()) builder.Add(compound, s);
    };

    // ─────────────────────────────────────────────────────────────────────────
    //  1. GABARIT ENVELOPPE — Boîte fil-de-fer
    //     Coin arrière bas gauche = (-RO, -W, 0)
    //     Coin avant haut droit  = (WB+FO, +W, H)
    // ─────────────────────────────────────────────────────────────────────────
    {
        // 8 sommets du parallélépipède
        gp_Pnt p[8] = {
            { -RO, -W,  0 }, { WB+FO, -W,  0 },   // bas arrière/avant droite
            { WB+FO,  W,  0 }, { -RO,  W,  0 },   // bas avant/arrière gauche
            { -RO, -W,  H }, { WB+FO, -W,  H },   // haut arrière/avant droite
            { WB+FO,  W,  H }, { -RO,  W,  H }    // haut avant/arrière gauche
        };

        // 12 arêtes de la boîte
        int edges[12][2] = {
            {0,1},{1,2},{2,3},{3,0},   // face basse
            {4,5},{5,6},{6,7},{7,4},   // face haute
            {0,4},{1,5},{2,6},{3,7}    // montants
        };
        for (auto& e : edges) {
            BRepBuilderAPI_MakeEdge edge(p[e[0]], p[e[1]]);
            if (edge.IsDone()) addShape(edge.Shape());
        }
    }

    // ─────────────────────────────────────────────────────────────────────────
    //  2. AXES DE ROUES — essieu avant et arrière
    //     + repères de centres de roues (petites croix)
    // ─────────────────────────────────────────────────────────────────────────
    {
        const double CROSS = 80.0;  // taille des croix (mm)

        // Essieu arrière (X=0) — de -TR à +TR
        {
            BRepBuilderAPI_MakeEdge axle(gp_Pnt(0,-TR,0), gp_Pnt(0,TR,0));
            if (axle.IsDone()) addShape(axle.Shape());
        }
        // Essieu avant (X=WB)
        {
            BRepBuilderAPI_MakeEdge axle(gp_Pnt(WB,-TF,0), gp_Pnt(WB,TF,0));
            if (axle.IsDone()) addShape(axle.Shape());
        }

        // Croix de centre de roue (4 roues)
        auto addCross = [&](double x, double y) {
            // Croix dans le plan YZ (plan roue)
            BRepBuilderAPI_MakeEdge eY(gp_Pnt(x,y-CROSS,0), gp_Pnt(x,y+CROSS,0));
            BRepBuilderAPI_MakeEdge eZ(gp_Pnt(x,y,0-CROSS), gp_Pnt(x,y,0+CROSS));
            if (eY.IsDone()) addShape(eY.Shape());
            if (eZ.IsDone()) addShape(eZ.Shape());
        };
        addCross(0,   -TR);  // RL
        addCross(0,    TR);  // RR
        addCross(WB,  -TF);  // FL
        addCross(WB,   TF);  // FR
    }

    // ─────────────────────────────────────────────────────────────────────────
    //  3. LIGNE D'EMPATTEMENT (axe longitudinal au sol, Y=0)
    // ─────────────────────────────────────────────────────────────────────────
    {
        BRepBuilderAPI_MakeEdge axisX(gp_Pnt(-RO,0,0), gp_Pnt(WB+FO,0,0));
        if (axisX.IsDone()) addShape(axisX.Shape());
    }

    // ─────────────────────────────────────────────────────────────────────────
    //  4. PLAN DE SYMÉTRIE — rectangle XZ (Y=0)
    //     Représenté par ses 4 diagonales pour le différencier de la boîte
    // ─────────────────────────────────────────────────────────────────────────
    {
        gp_Pnt s[4] = {
            {-RO,   0, 0}, {WB+FO, 0, 0},
            {WB+FO, 0, H}, {-RO,   0, H}
        };
        // Contour
        for (int i = 0; i < 4; i++) {
            BRepBuilderAPI_MakeEdge e(s[i], s[(i+1)%4]);
            if (e.IsDone()) addShape(e.Shape());
        }
        // Diagonales (visuel plan de symétrie)
        BRepBuilderAPI_MakeEdge d1(s[0], s[2]);
        BRepBuilderAPI_MakeEdge d2(s[1], s[3]);
        if (d1.IsDone()) addShape(d1.Shape());
        if (d2.IsDone()) addShape(d2.Shape());
    }

    // ─────────────────────────────────────────────────────────────────────────
    //  5. CENTRE DE GRAVITÉ — sphère + 3 lignes de repère
    // ─────────────────────────────────────────────────────────────────────────
    {
        const Base::Vector3f& cog = CenterOfGravity.getValue();
        gp_Pnt cogPnt(cog.x, cog.y, cog.z);

        // Petite sphère (rayon 40mm)
        BRepPrimAPI_MakeSphere sphere(cogPnt, 40.0);
        if (sphere.IsDone()) addShape(sphere.Shape());

        // Lignes de repère vers les plans de référence
        const double LR = 120.0;  // longueur repère
        BRepBuilderAPI_MakeEdge eX(cogPnt, gp_Pnt(cog.x+LR, cog.y, cog.z));
        BRepBuilderAPI_MakeEdge eY(cogPnt, gp_Pnt(cog.x, cog.y+LR, cog.z));
        BRepBuilderAPI_MakeEdge eZ(cogPnt, gp_Pnt(cog.x, cog.y, cog.z+LR));
        if (eX.IsDone()) addShape(eX.Shape());
        if (eY.IsDone()) addShape(eY.Shape());
        if (eZ.IsDone()) addShape(eZ.Shape());

        // Projection au sol (ligne pointillée simulée par points)
        BRepBuilderAPI_MakeEdge proj(cogPnt, gp_Pnt(cog.x, cog.y, 0));
        if (proj.IsDone()) addShape(proj.Shape());
    }

    // ─────────────────────────────────────────────────────────────────────────
    //  6. LIGNE DE VOIE (track width) — avant et arrière
    //     Matérialise la largeur de voie au sol
    // ─────────────────────────────────────────────────────────────────────────
    {
        // Avant
        BRepBuilderAPI_MakeEdge tfLine(gp_Pnt(WB,-TF,0), gp_Pnt(WB,TF,0));
        // Arrière
        BRepBuilderAPI_MakeEdge trLine(gp_Pnt(0,-TR,0), gp_Pnt(0,TR,0));

        // Ligne reliant les centres de voie avant/arrière (gauche)
        BRepBuilderAPI_MakeEdge leftLine(gp_Pnt(0,TR,0), gp_Pnt(WB,TF,0));
        // idem droite
        BRepBuilderAPI_MakeEdge rightLine(gp_Pnt(0,-TR,0), gp_Pnt(WB,-TF,0));

        if (tfLine.IsDone())    addShape(tfLine.Shape());
        if (trLine.IsDone())    addShape(trLine.Shape());
        if (leftLine.IsDone())  addShape(leftLine.Shape());
        if (rightLine.IsDone()) addShape(rightLine.Shape());
    }

    // ─────────────────────────────────────────────────────────────────────────
    //  Attache le compound à la Shape de l'objet FreeCAD
    // ─────────────────────────────────────────────────────────────────────────
    if (!compound.IsNull()) {
        // Récupère la propriété Shape via PartFeature (si héritage Part)
        // Sinon on stocke dans une propriété dédiée
        // Note : DocumentObjectGroup n'a pas de Shape — on la stocke
        //        dans une propriété App::PropertyPartShape ajoutée au constructeur
        Shape.setValue(Part::TopoShape(compound));
    }

    Base::Console().Log(
        "AutomotiveVehicle '%s' : gabarit reconstruit "
        "(WB=%.0f L=%.0f W=%.0f H=%.0f)\n",
        getNameInDocument(),
        WB, L, W*2, H
    );
}
