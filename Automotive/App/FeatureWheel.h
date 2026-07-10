// src/Mod/Automotive/App/FeatureWheel.h
// ─────────────────────────────────────────────────────────────────────────────
//  Objet Document C++ : Roue paramétrique ETRTO
//  Géométrie : jante cylindrique + tore pneumatique (OCCT)
//  Propriétés cinématiques : carrossage, pincement, offset jante
// ─────────────────────────────────────────────────────────────────────────────

#ifndef AUTOMOTIVE_FEATUREWHEEL_H
#define AUTOMOTIVE_FEATUREWHEEL_H

#include "PreCompiled.h"
#include <App/DocumentObject.h>
#include <App/PropertyStandard.h>
#include <App/PropertyUnits.h>
#include <Mod/Part/App/PartFeature.h>

namespace Automotive {

class AutomotiveAppExport FeatureWheel : public Part::Feature
{
    PROPERTY_HEADER_WITH_OVERRIDE(Automotive::FeatureWheel);

public:
    FeatureWheel();
    ~FeatureWheel() override = default;

    // ── Pneumatique (notation ETRTO : 225/45 R17) ────────────────────────────
    App::PropertyInteger     TireWidth;     // largeur section (mm)
    App::PropertyInteger     AspectRatio;   // rapport d'aspect (%)
    App::PropertyFloat       RimDiameter;   // Ø jante (pouces)

    // ── Jante ─────────────────────────────────────────────────────────────────
    App::PropertyFloat       RimWidth;      // largeur jante (pouces)
    App::PropertyFloat       Offset;        // déport ET (mm)

    // ── Cinématique ───────────────────────────────────────────────────────────
    App::PropertyFloat       Camber;        // carrossage (°)  + = positif
    App::PropertyFloat       Toe;           // pincement (mm)  + = pincé
    App::PropertyEnumeration Position;      // FL | FR | RL | RR

    // ── Calculées (lecture seule) ─────────────────────────────────────────────
    App::PropertyFloat       StaticRadius;
    App::PropertyFloat       LoadedRadius;
    App::PropertyFloat       RollingCircumference;
    App::PropertyFloat       SectionHeight;

    // ── API FreeCAD ──────────────────────────────────────────────────────────
    App::DocumentObjectExecReturn* execute() override;
    short mustExecute() const override;

    const char* getViewProviderName() const override {
        return "AutomotiveGui::ViewProviderWheel";
    }

private:
    void computeDimensions();
    void buildGeometry();

    // Conversion pouce → mm
    static constexpr double INCH_MM = 25.4;

    static const char* PositionEnums[];
};

} // namespace Automotive
#endif
