// src/Mod/Automotive/Gui/ViewProviderWheel.cpp
#include "PreCompiled.h"
#include "ViewProviderWheel.h"
#include "../App/FeatureWheel.h"

#include <Inventor/nodes/SoSeparator.h>
#include <Inventor/nodes/SoMaterial.h>
#include <Inventor/nodes/SoDrawStyle.h>

using namespace AutomotiveGui;

PROPERTY_SOURCE(AutomotiveGui::ViewProviderWheel, Gui::ViewProviderGeometryObject)

ViewProviderWheel::ViewProviderWheel()
{
    ADD_PROPERTY_TYPE(RimColor,
        (App::Color(0.75f, 0.75f, 0.75f)),   // argent aluminium
        "Display", App::Prop_None, "Couleur jante");

    ADD_PROPERTY_TYPE(TireColor,
        (App::Color(0.12f, 0.12f, 0.12f)),   // noir pneu
        "Display", App::Prop_None, "Couleur pneumatique");

    ADD_PROPERTY_TYPE(ShowKinematicAxes, (false),
        "Display", App::Prop_None, "Afficher les axes cinématiques (carrossage, pincement)");

    ShapeColor.setValue(App::Color(0.15f, 0.15f, 0.15f));
    Transparency.setValue(0);
}

void ViewProviderWheel::attach(App::DocumentObject* obj)
{
    Gui::ViewProviderGeometryObject::attach(obj);

    // Deux nœuds séparés pour jante et pneu
    m_rimNode  = new SoSeparator();
    m_tireNode = new SoSeparator();

    m_rimMat  = new SoMaterial();
    m_tireMat = new SoMaterial();

    m_rimMat->diffuseColor.setValue( 0.75f, 0.75f, 0.75f);
    m_rimMat->specularColor.setValue(0.9f,  0.9f,  0.9f);
    m_rimMat->shininess.setValue(0.8f);

    m_tireMat->diffuseColor.setValue(0.12f, 0.12f, 0.12f);
    m_tireMat->specularColor.setValue(0.2f, 0.2f,  0.2f);
    m_tireMat->shininess.setValue(0.15f);

    m_rimNode->addChild(m_rimMat);
    m_tireNode->addChild(m_tireMat);

    SoSeparator* root = new SoSeparator();
    root->addChild(m_rimNode);
    root->addChild(m_tireNode);
    addDisplayMaskMode(root, "Shaded");
}

void ViewProviderWheel::updateData(const App::Property* prop)
{
    Gui::ViewProviderGeometryObject::updateData(prop);
    updateMaterials();
}

void ViewProviderWheel::updateMaterials()
{
    if (!m_rimMat || !m_tireMat) return;

    const App::Color& rc = RimColor.getValue();
    const App::Color& tc = TireColor.getValue();

    m_rimMat->diffuseColor.setValue(rc.r, rc.g, rc.b);
    m_tireMat->diffuseColor.setValue(tc.r, tc.g, tc.b);
}

void ViewProviderWheel::onChanged(const App::Property* prop)
{
    Gui::ViewProviderGeometryObject::onChanged(prop);
    if (prop == &RimColor || prop == &TireColor)
        updateMaterials();
}

QIcon ViewProviderWheel::getIcon() const
{
    return QIcon(":/Automotive/icons/wheel.svg");
}

std::vector<std::string> ViewProviderWheel::getDisplayModes() const
{
    return {"Shaded", "Wireframe", "Flat Lines"};
}
