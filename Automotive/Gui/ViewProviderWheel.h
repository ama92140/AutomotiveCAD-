// src/Mod/Automotive/Gui/ViewProviderWheel.h
#ifndef AUTOMOTIVE_VIEWPROVIDERWHEEL_H
#define AUTOMOTIVE_VIEWPROVIDERWHEEL_H

#include "PreCompiled.h"
#include <Gui/ViewProviderGeometryObject.h>
#include <App/PropertyStandard.h>

namespace AutomotiveGui {

class AutomotiveGuiExport ViewProviderWheel
    : public Gui::ViewProviderGeometryObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(AutomotiveGui::ViewProviderWheel);

public:
    ViewProviderWheel();

    // Couleurs séparées jante / pneumatique
    App::PropertyColor  RimColor;
    App::PropertyColor  TireColor;
    App::PropertyBool   ShowKinematicAxes;  // affiche carrossage/pincement

    void attach(App::DocumentObject* obj) override;
    void updateData(const App::Property* prop) override;
    QIcon getIcon() const override;
    std::vector<std::string> getDisplayModes() const override;

protected:
    void onChanged(const App::Property* prop) override;

private:
    SoSeparator*  m_rimNode  = nullptr;
    SoMaterial*   m_rimMat   = nullptr;
    SoSeparator*  m_tireNode = nullptr;
    SoMaterial*   m_tireMat  = nullptr;

    void updateMaterials();
};

} // namespace AutomotiveGui
#endif
