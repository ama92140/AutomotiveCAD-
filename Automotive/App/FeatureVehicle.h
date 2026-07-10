// src/Mod/Automotive/App/FeatureVehicle.h
// ─────────────────────────────────────────────────────────────────────────────
//  Objet Document C++ : AutomotiveVehicle
//  Conteneur racine du projet véhicule.
//  Hérite de App::DocumentObjectGroup pour gérer les enfants (châssis, roues…)
// ─────────────────────────────────────────────────────────────────────────────

#ifndef AUTOMOTIVE_FEATUREVEHICLE_H
#define AUTOMOTIVE_FEATUREVEHICLE_H

#include "PreCompiled.h"
#include <App/DocumentObjectGroup.h>
#include <App/PropertyStandard.h>
#include <App/PropertyUnits.h>

namespace Automotive {

class AutomotiveAppExport FeatureVehicle : public App::DocumentObjectGroup
{
    PROPERTY_HEADER_WITH_OVERRIDE(Automotive::FeatureVehicle);

public:
    FeatureVehicle();
    ~FeatureVehicle() override = default;

    // ── Propriétés publiques ─────────────────────────────────────────────────

    // Identification
    App::PropertyString      VehicleName;
    App::PropertyString      Manufacturer;
    App::PropertyString      Program;
    App::PropertyString      ModelYear;
    App::PropertyEnumeration BodyStyle;

    // Géométrie globale
    App::PropertyLength      Wheelbase;
    App::PropertyLength      TrackFront;
    App::PropertyLength      TrackRear;
    App::PropertyLength      OverallLength;
    App::PropertyLength      OverallWidth;
    App::PropertyLength      OverallHeight;
    App::PropertyLength      FrontOverhang;
    App::PropertyLength      RearOverhang;

    // Masse / CdG
    App::PropertyFloat       CurbWeight;
    App::PropertyFloat       GrossWeight;
    App::PropertyVector      CenterOfGravity;
    App::PropertyFloat       FrontAxleLoad;

    // Powertrain
    App::PropertyEnumeration PowertrainType;
    App::PropertyFloat       MaxPower;
    App::PropertyFloat       MaxTorque;

    // ── API FreeCAD ──────────────────────────────────────────────────────────
    App::DocumentObjectExecReturn* execute() override;
    const char* getViewProviderName() const override {
        return "AutomotiveGui::ViewProviderVehicle";
    }
    short mustExecute() const override;

    // ── Métadonnées FreeCAD ──────────────────────────────────────────────────
    const char* getTypeId() const override;
    static const char* staticTypeId() { return "Automotive::FeatureVehicle"; }

private:
    void buildWireframe();

    static const char* BodyStyleEnums[];
    static const char* PowertrainTypeEnums[];
};

} // namespace Automotive

#endif // AUTOMOTIVE_FEATUREVEHICLE_H
