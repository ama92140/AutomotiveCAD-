// src/Mod/Automotive/Gui/ViewProviderVehicle.cpp
// ─────────────────────────────────────────────────────────────────────────────
//  Rendu 3D du FeatureVehicle via Coin3D (Open Inventor).
//
//  Architecture du scenegraph :
//
//  m_rootNode (SoSeparator)
//   ├── m_boxNode       (SoSeparator)
//   │    ├── m_boxMat   (SoMaterial)     ← bleu clair, transparent
//   │    └── SoShapeHints + SoIndexedLineSet (arêtes boîte)
//   │
//   ├── m_axleNode      (SoSeparator)
//   │    ├── m_axleMat  (SoMaterial)     ← rouge
//   │    └── SoIndexedLineSet (axes de roues + croix)
//   │
//   ├── m_cogNode       (SoSeparator)
//   │    ├── m_cogMat   (SoMaterial)     ← jaune
//   │    └── SoSphere + SoLineSet (repères CdG)
//   │
//   └── m_symPlaneNode  (SoSeparator)
//        ├── m_symPlaneMat (SoMaterial)  ← vert, très transparent
//        └── SoIndexedFaceSet (plan de symétrie)
// ─────────────────────────────────────────────────────────────────────────────

#include "PreCompiled.h"
#include "ViewProviderVehicle.h"
#include "../App/FeatureVehicle.h"

// FreeCAD GUI
#include <Gui/Application.h>
#include <Gui/Document.h>
#include <Gui/MainWindow.h>
#include <Gui/Control.h>

// Coin3D (Open Inventor)
#include <Inventor/nodes/SoSeparator.h>
#include <Inventor/nodes/SoMaterial.h>
#include <Inventor/nodes/SoDrawStyle.h>
#include <Inventor/nodes/SoCoordinate3.h>
#include <Inventor/nodes/SoIndexedLineSet.h>
#include <Inventor/nodes/SoIndexedFaceSet.h>
#include <Inventor/nodes/SoSphere.h>
#include <Inventor/nodes/SoTranslation.h>
#include <Inventor/nodes/SoTransform.h>
#include <Inventor/nodes/SoShapeHints.h>
#include <Inventor/nodes/SoLightModel.h>

// Qt
#include <QMenu>
#include <QIcon>
#include <QMessageBox>

// Base
#include <Base/Console.h>

using namespace AutomotiveGui;

PROPERTY_SOURCE(AutomotiveGui::ViewProviderVehicle, Gui::ViewProviderGeometryObject)

// ─────────────────────────────────────────────────────────────────────────────
//  Constructeur
// ─────────────────────────────────────────────────────────────────────────────

ViewProviderVehicle::ViewProviderVehicle()
{
    // ── Propriétés visuelles ─────────────────────────────────────────────────
    ADD_PROPERTY_TYPE(BoundingBoxColor,
        (App::Color(0.2f, 0.5f, 1.0f)),
        "Display", App::Prop_None, "Couleur gabarit enveloppe");

    ADD_PROPERTY_TYPE(AxleColor,
        (App::Color(1.0f, 0.2f, 0.2f)),
        "Display", App::Prop_None, "Couleur axes de roues");

    ADD_PROPERTY_TYPE(CogColor,
        (App::Color(1.0f, 0.85f, 0.0f)),
        "Display", App::Prop_None, "Couleur centre de gravité");

    ADD_PROPERTY_TYPE(SymmetryPlaneColor,
        (App::Color(0.2f, 1.0f, 0.4f)),
        "Display", App::Prop_None, "Couleur plan de symétrie");

    ADD_PROPERTY_TYPE(WireframeOpacity, (0.15f),
        "Display", App::Prop_None, "Opacité global fil-de-fer (0=transparent, 1=opaque)");

    ADD_PROPERTY_TYPE(ShowAxles,        (true),
        "Display", App::Prop_None, "Afficher les axes de roues");

    ADD_PROPERTY_TYPE(ShowCog,          (true),
        "Display", App::Prop_None, "Afficher le centre de gravité");

    ADD_PROPERTY_TYPE(ShowSymmetryPlane,(true),
        "Display", App::Prop_None, "Afficher le plan de symétrie");

    // Surcharge des valeurs du parent
    ShapeColor.setValue(App::Color(0.2f, 0.5f, 1.0f));
    Transparency.setValue(80);
    LineWidth.setValue(2.0f);
}

// ─────────────────────────────────────────────────────────────────────────────
//  attach() — Création du scenegraph Coin3D
// ─────────────────────────────────────────────────────────────────────────────

void ViewProviderVehicle::attach(App::DocumentObject* obj)
{
    // Appel parent (construit le nœud de base pcRoot)
    Gui::ViewProviderGeometryObject::attach(obj);

    buildSceneGraph();
}

void ViewProviderVehicle::buildSceneGraph()
{
    // ── Nœud racine ──────────────────────────────────────────────────────────
    m_rootNode = new SoSeparator();
    m_rootNode->ref();

    // ── Désactive l'éclairage (rendu fil-de-fer uniforme) ────────────────────
    SoLightModel* lm = new SoLightModel();
    lm->model = SoLightModel::BASE_COLOR;
    m_rootNode->addChild(lm);

    // ─────────────────────────────────────────────────────────────────────────
    //  Nœud : gabarit enveloppe (boîte bleue)
    // ─────────────────────────────────────────────────────────────────────────
    m_boxNode = new SoSeparator();
    m_boxMat  = new SoMaterial();
    m_boxMat->diffuseColor.setValue(0.2f, 0.5f, 1.0f);
    m_boxMat->transparency.setValue(0.85f);

    SoDrawStyle* boxStyle = new SoDrawStyle();
    boxStyle->style     = SoDrawStyle::LINES;
    boxStyle->lineWidth = 2.0f;

    m_boxNode->addChild(m_boxMat);
    m_boxNode->addChild(boxStyle);
    // La géométrie sera ajoutée par updateData()
    m_rootNode->addChild(m_boxNode);

    // ─────────────────────────────────────────────────────────────────────────
    //  Nœud : axes de roues (rouge)
    // ─────────────────────────────────────────────────────────────────────────
    m_axleNode = new SoSeparator();
    m_axleMat  = new SoMaterial();
    m_axleMat->diffuseColor.setValue(1.0f, 0.2f, 0.2f);
    m_axleMat->transparency.setValue(0.0f);

    SoDrawStyle* axleStyle = new SoDrawStyle();
    axleStyle->style     = SoDrawStyle::LINES;
    axleStyle->lineWidth = 3.0f;

    m_axleNode->addChild(m_axleMat);
    m_axleNode->addChild(axleStyle);
    m_rootNode->addChild(m_axleNode);

    // ─────────────────────────────────────────────────────────────────────────
    //  Nœud : Centre de Gravité (jaune — sphère + repères)
    // ─────────────────────────────────────────────────────────────────────────
    m_cogNode = new SoSeparator();
    m_cogMat  = new SoMaterial();
    m_cogMat->diffuseColor.setValue(1.0f, 0.85f, 0.0f);
    m_cogMat->transparency.setValue(0.0f);
    m_cogNode->addChild(m_cogMat);
    m_rootNode->addChild(m_cogNode);

    // ─────────────────────────────────────────────────────────────────────────
    //  Nœud : Plan de symétrie (vert transparent)
    // ─────────────────────────────────────────────────────────────────────────
    m_symPlaneNode = new SoSeparator();
    m_symPlaneMat  = new SoMaterial();
    m_symPlaneMat->diffuseColor.setValue(0.2f, 1.0f, 0.4f);
    m_symPlaneMat->transparency.setValue(0.92f);

    SoShapeHints* hints = new SoShapeHints();
    hints->vertexOrdering = SoShapeHints::COUNTERCLOCKWISE;
    hints->shapeType      = SoShapeHints::UNKNOWN_SHAPE_TYPE;

    m_symPlaneNode->addChild(m_symPlaneMat);
    m_symPlaneNode->addChild(hints);
    m_rootNode->addChild(m_symPlaneNode);

    // Ajoute la racine au parent (nœud FreeCAD hérité)
    addDisplayMaskMode(m_rootNode, "Wireframe");
}

// ─────────────────────────────────────────────────────────────────────────────
//  updateData() — Mis à jour à chaque recompute de l'objet
// ─────────────────────────────────────────────────────────────────────────────

void ViewProviderVehicle::updateData(const App::Property* prop)
{
    Gui::ViewProviderGeometryObject::updateData(prop);

    auto* feat = dynamic_cast<Automotive::FeatureVehicle*>(getObject());
    if (!feat) return;

    const std::string pname = prop->getName();

    // Reconstruction complète si géométrie changée
    if (pname == "Shape" ||
        pname == "Wheelbase"     || pname == "TrackFront"  ||
        pname == "TrackRear"     || pname == "OverallLength" ||
        pname == "OverallWidth"  || pname == "OverallHeight" ||
        pname == "FrontOverhang" || pname == "RearOverhang"  ||
        pname == "CenterOfGravity")
    {
        rebuildCoinGeometry(feat);
    }

    if (pname.find("Color") != std::string::npos ||
        pname == "WireframeOpacity")
        updateColors();

    if (pname.find("Show") != std::string::npos)
        updateVisibility();
}

// ─────────────────────────────────────────────────────────────────────────────
//  rebuildCoinGeometry() — Reconstruit les nœuds Coin3D
// ─────────────────────────────────────────────────────────────────────────────

void ViewProviderVehicle::rebuildCoinGeometry(Automotive::FeatureVehicle* feat)
{
    if (!feat || !m_boxNode) return;

    const double WB = feat->Wheelbase.getValue();
    const double TF = feat->TrackFront.getValue() / 2.0;
    const double TR = feat->TrackRear.getValue()  / 2.0;
    const double L  = feat->OverallLength.getValue();
    const double W  = feat->OverallWidth.getValue() / 2.0;
    const double H  = feat->OverallHeight.getValue();
    const double FO = feat->FrontOverhang.getValue();
    const double RO = L - WB - FO;

    // ─── 1. Gabarit enveloppe (fils de m_boxNode) ────────────────────────────
    {
        // Nettoie les enfants géométriques (conserve mat + style = 2 premiers)
        while (m_boxNode->getNumChildren() > 2)
            m_boxNode->removeChild(m_boxNode->getNumChildren()-1);

        // 8 sommets boîte enveloppe
        SoCoordinate3* coords = new SoCoordinate3();
        coords->point.set1Value(0, (float)(-RO),     (float)(-W),    0.f);
        coords->point.set1Value(1, (float)(WB+FO),   (float)(-W),    0.f);
        coords->point.set1Value(2, (float)(WB+FO),   (float)( W),    0.f);
        coords->point.set1Value(3, (float)(-RO),     (float)( W),    0.f);
        coords->point.set1Value(4, (float)(-RO),     (float)(-W),    (float)H);
        coords->point.set1Value(5, (float)(WB+FO),   (float)(-W),    (float)H);
        coords->point.set1Value(6, (float)(WB+FO),   (float)( W),    (float)H);
        coords->point.set1Value(7, (float)(-RO),     (float)( W),    (float)H);

        // 12 arêtes × 3 indices (i, j, -1)
        SoIndexedLineSet* lines = new SoIndexedLineSet();
        int32_t idx[] = {
            0,1,-1, 1,2,-1, 2,3,-1, 3,0,-1,   // face basse
            4,5,-1, 5,6,-1, 6,7,-1, 7,4,-1,   // face haute
            0,4,-1, 1,5,-1, 2,6,-1, 3,7,-1    // montants
        };
        lines->coordIndex.setValues(0, 36, idx);

        m_boxNode->addChild(coords);
        m_boxNode->addChild(lines);
    }

    // ─── 2. Axes de roues (fils de m_axleNode) ───────────────────────────────
    {
        while (m_axleNode->getNumChildren() > 2)
            m_axleNode->removeChild(m_axleNode->getNumChildren()-1);

        const float CROSS = 80.f;
        // Points : essieu AR gauche, droite, AV gauche, droite + croix (4×2)
        SoCoordinate3* ac = new SoCoordinate3();
        // essieu AR
        ac->point.set1Value(0,  0.f,  (float)(-TR), 0.f);
        ac->point.set1Value(1,  0.f,  (float)( TR), 0.f);
        // essieu AV
        ac->point.set1Value(2,  (float)WB, (float)(-TF), 0.f);
        ac->point.set1Value(3,  (float)WB, (float)( TF), 0.f);
        // croix RL (Y-,Z)
        ac->point.set1Value(4,  0.f, (float)(-TR)-CROSS, 0.f);
        ac->point.set1Value(5,  0.f, (float)(-TR)+CROSS, 0.f);
        ac->point.set1Value(6,  0.f, (float)(-TR), -CROSS);
        ac->point.set1Value(7,  0.f, (float)(-TR),  CROSS);
        // croix RR
        ac->point.set1Value(8,  0.f, (float)( TR)-CROSS, 0.f);
        ac->point.set1Value(9,  0.f, (float)( TR)+CROSS, 0.f);
        ac->point.set1Value(10, 0.f, (float)( TR), -CROSS);
        ac->point.set1Value(11, 0.f, (float)( TR),  CROSS);
        // croix FL
        ac->point.set1Value(12, (float)WB, (float)(-TF)-CROSS, 0.f);
        ac->point.set1Value(13, (float)WB, (float)(-TF)+CROSS, 0.f);
        ac->point.set1Value(14, (float)WB, (float)(-TF), -CROSS);
        ac->point.set1Value(15, (float)WB, (float)(-TF),  CROSS);
        // croix FR
        ac->point.set1Value(16, (float)WB, (float)( TF)-CROSS, 0.f);
        ac->point.set1Value(17, (float)WB, (float)( TF)+CROSS, 0.f);
        ac->point.set1Value(18, (float)WB, (float)( TF), -CROSS);
        ac->point.set1Value(19, (float)WB, (float)( TF),  CROSS);

        SoIndexedLineSet* al = new SoIndexedLineSet();
        int32_t aidx[] = {
            0,1,-1, 2,3,-1,              // essieux
            4,5,-1, 6,7,-1,              // croix RL
            8,9,-1, 10,11,-1,            // croix RR
            12,13,-1, 14,15,-1,          // croix FL
            16,17,-1, 18,19,-1           // croix FR
        };
        al->coordIndex.setValues(0, 30, aidx);

        m_axleNode->addChild(ac);
        m_axleNode->addChild(al);
    }

    // ─── 3. Centre de Gravité ─────────────────────────────────────────────────
    {
        while (m_cogNode->getNumChildren() > 1)
            m_cogNode->removeChild(m_cogNode->getNumChildren()-1);

        const Base::Vector3f& cog = feat->CenterOfGravity.getValue();

        SoTranslation* tr = new SoTranslation();
        tr->translation.setValue((float)cog.x, (float)cog.y, (float)cog.z);

        SoSphere* sphere = new SoSphere();
        sphere->radius = 40.0f;

        m_cogNode->addChild(tr);
        m_cogNode->addChild(sphere);
    }

    // ─── 4. Plan de symétrie ──────────────────────────────────────────────────
    {
        while (m_symPlaneNode->getNumChildren() > 2)
            m_symPlaneNode->removeChild(m_symPlaneNode->getNumChildren()-1);

        SoCoordinate3* sc = new SoCoordinate3();
        sc->point.set1Value(0, (float)(-RO),   0.f, 0.f);
        sc->point.set1Value(1, (float)(WB+FO), 0.f, 0.f);
        sc->point.set1Value(2, (float)(WB+FO), 0.f, (float)H);
        sc->point.set1Value(3, (float)(-RO),   0.f, (float)H);

        SoIndexedFaceSet* face = new SoIndexedFaceSet();
        int32_t fidx[] = {0, 1, 2, 3, -1};
        face->coordIndex.setValues(0, 5, fidx);

        m_symPlaneNode->addChild(sc);
        m_symPlaneNode->addChild(face);
    }
}

// ─────────────────────────────────────────────────────────────────────────────
//  Couleurs et visibilité
// ─────────────────────────────────────────────────────────────────────────────

void ViewProviderVehicle::updateColors()
{
    if (!m_boxMat) return;

    auto toSb = [](const App::Color& c) -> SbColor {
        return SbColor(c.r, c.g, c.b);
    };

    const float opacity = WireframeOpacity.getValue();

    m_boxMat->diffuseColor.setValue(toSb(BoundingBoxColor.getValue()));
    m_boxMat->transparency.setValue(1.0f - opacity);

    m_axleMat->diffuseColor.setValue(toSb(AxleColor.getValue()));
    m_axleMat->transparency.setValue(0.0f);

    m_cogMat->diffuseColor.setValue(toSb(CogColor.getValue()));

    m_symPlaneMat->diffuseColor.setValue(toSb(SymmetryPlaneColor.getValue()));
    m_symPlaneMat->transparency.setValue(0.92f);
}

void ViewProviderVehicle::updateVisibility()
{
    if (m_axleNode)    m_axleNode->whichChild    = ShowAxles.getValue()         ? SO_SWITCH_ALL : SO_SWITCH_NONE;
    if (m_cogNode)     m_cogNode->whichChild      = ShowCog.getValue()           ? SO_SWITCH_ALL : SO_SWITCH_NONE;
    if (m_symPlaneNode) m_symPlaneNode->whichChild = ShowSymmetryPlane.getValue() ? SO_SWITCH_ALL : SO_SWITCH_NONE;
}

void ViewProviderVehicle::onChanged(const App::Property* prop)
{
    Gui::ViewProviderGeometryObject::onChanged(prop);

    if (prop == &BoundingBoxColor || prop == &AxleColor ||
        prop == &CogColor         || prop == &SymmetryPlaneColor ||
        prop == &WireframeOpacity)
        updateColors();

    if (prop == &ShowAxles || prop == &ShowCog || prop == &ShowSymmetryPlane)
        updateVisibility();
}

// ─────────────────────────────────────────────────────────────────────────────
//  Double-clic → ouvre le Task Panel
// ─────────────────────────────────────────────────────────────────────────────

bool ViewProviderVehicle::doubleClicked()
{
    return setEdit(0);
}

bool ViewProviderVehicle::setEdit(int mode)
{
    Q_UNUSED(mode);
    // Lance le Task Panel de propriétés véhicule
    // (implémenté dans panels/TaskVehicleProperties)
    // Gui::Control().showDialog(new TaskVehicleProperties(this));
    Base::Console().Message("[Automotive] Edit Vehicle — Task Panel (TODO Phase 2)\n");
    return true;
}

void ViewProviderVehicle::unsetEdit(int mode)
{
    Q_UNUSED(mode);
    Gui::Control().closeDialog();
}

// ─────────────────────────────────────────────────────────────────────────────
//  Menu contextuel
// ─────────────────────────────────────────────────────────────────────────────

void ViewProviderVehicle::setupContextMenu(QMenu* menu, QAction* defaultAction)
{
    Gui::ViewProviderGeometryObject::setupContextMenu(menu, defaultAction);

    menu->addSeparator();
    QAction* editAct = menu->addAction(QObject::tr("Propriétés du véhicule…"));
    QObject::connect(editAct, &QAction::triggered, [this]() {
        setEdit(0);
    });

    QAction* fitAct = menu->addAction(QObject::tr("Centrer la vue"));
    QObject::connect(fitAct, &QAction::triggered, [this]() {
        Gui::Application::Instance->activeDocument()->activeView()->fitAll();
    });
}

// ─────────────────────────────────────────────────────────────────────────────
//  Icône et modes d'affichage
// ─────────────────────────────────────────────────────────────────────────────

QIcon ViewProviderVehicle::getIcon() const
{
    return QIcon(QString::fromStdString(
        Automotive::getIcon("vehicle.svg")  // fonction utilitaire Automotive.h
    ));
}

std::vector<std::string> ViewProviderVehicle::getDisplayModes() const
{
    return {"Wireframe", "Shaded", "BoundingBox"};
}

std::string ViewProviderVehicle::getDefaultDisplayMode() const
{
    return "Wireframe";
}

void ViewProviderVehicle::setDisplayMode(const char* mode)
{
    if (std::string(mode) == "Wireframe")
        setDisplayMaskMode("Wireframe");
    else
        Gui::ViewProviderGeometryObject::setDisplayMode(mode);
}
