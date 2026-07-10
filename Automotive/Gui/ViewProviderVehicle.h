// src/Mod/Automotive/Gui/ViewProviderVehicle.h
// ─────────────────────────────────────────────────────────────────────────────
//  ViewProvider C++ pour FeatureVehicle.
//  Gère :
//   - Rendu 3D différencié (arêtes boîte / axes / CdG)
//   - Couleurs par couche (AIS_Shape avec style)
//   - Menu contextuel (clic droit dans l'arbre)
//   - Task Panel à l'activation (double-clic)
//   - Sélection / mise en surbrillance
// ─────────────────────────────────────────────────────────────────────────────

#ifndef AUTOMOTIVE_VIEWPROVIDERVEHICLE_H
#define AUTOMOTIVE_VIEWPROVIDERVEHICLE_H

#include "PreCompiled.h"

#include <Gui/ViewProviderGeometryObject.h>
#include <App/PropertyStandard.h>

// Qt
#include <QObject>

namespace AutomotiveGui {

class AutomotiveGuiExport ViewProviderVehicle
    : public Gui::ViewProviderGeometryObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(AutomotiveGui::ViewProviderVehicle);

    Q_OBJECT

public:
    ViewProviderVehicle();
    ~ViewProviderVehicle() override = default;

    // ── Propriétés visuelles ─────────────────────────────────────────────────
    App::PropertyColor   BoundingBoxColor;   // couleur gabarit enveloppe
    App::PropertyColor   AxleColor;          // couleur axes de roues
    App::PropertyColor   CogColor;           // couleur sphère CdG
    App::PropertyColor   SymmetryPlaneColor; // couleur plan de symétrie
    App::PropertyFloat   WireframeOpacity;   // transparence globale (0-1)
    App::PropertyBool    ShowAxles;          // afficher axes de roues
    App::PropertyBool    ShowCog;            // afficher le CdG
    App::PropertyBool    ShowSymmetryPlane;

    // ── API ViewProvider ─────────────────────────────────────────────────────
    void attach(App::DocumentObject* obj) override;
    void updateData(const App::Property* prop) override;

    bool doubleClicked() override;          // ouvre le Task Panel
    bool setEdit(int mode) override;
    void unsetEdit(int mode) override;

    QIcon getIcon() const override;

    // Menu contextuel clic droit
    void setupContextMenu(QMenu* menu, QAction* defaultAction) override;

    // Modes d'affichage
    std::vector<std::string> getDisplayModes() const override;
    std::string getDefaultDisplayMode() const override;
    void setDisplayMode(const char* mode) override;

protected:
    void onChanged(const App::Property* prop) override;

private:
    // ── Nœuds Coin3D (scenegraph Open Inventor) ──────────────────────────────
    // Chaque groupe de shapes reçoit sa propre couleur/style
    SoSeparator*    m_rootNode        = nullptr;

    SoSeparator*    m_boxNode         = nullptr;  // gabarit enveloppe
    SoMaterial*     m_boxMat          = nullptr;

    SoSeparator*    m_axleNode        = nullptr;  // axes de roues
    SoMaterial*     m_axleMat         = nullptr;

    SoSeparator*    m_cogNode         = nullptr;  // CdG
    SoMaterial*     m_cogMat          = nullptr;

    SoSeparator*    m_symPlaneNode    = nullptr;  // plan de symétrie
    SoMaterial*     m_symPlaneMat     = nullptr;

    void buildSceneGraph();
    void updateColors();
    void updateVisibility();
};

} // namespace AutomotiveGui

#endif // AUTOMOTIVE_VIEWPROVIDERVEHICLE_H
