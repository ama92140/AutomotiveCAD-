// src/Mod/Automotive/App/AppAutomotive.cpp
// ─────────────────────────────────────────────────────────────────────────────
//  Initialisation du module C++ App.
//  - Enregistre les types de Document Objects auprès de FreeCAD
//  - Fournit PyInit_AutomotiveApp (point d'entrée Python)
//  Structure identique à Part/App/AppPart.cpp
// ─────────────────────────────────────────────────────────────────────────────

#include "PreCompiled.h"

#include <Base/Console.h>
#include <App/Application.h>

// Nos types
#include "FeatureVehicle.h"
#include "FeatureAxisSystem.h"
#include "FeatureWheel.h"
#include "FeatureChassis.h"
#include "FeatureAdvSurface.h"

// Module Python (généré ou manuel)
// #include "AutomotiveAppPy.h"

namespace Automotive {

// ── Enregistrement des types ──────────────────────────────────────────────────
//  Appelé par FreeCAD au chargement du module.
//  Chaque type doit être enregistré pour que FreeCAD puisse
//  désérialiser les fichiers .FCStd contenant ces objets.

void registerTypes()
{
    FeatureVehicle::init();
    FeatureAxisSystem::init();
    FeatureWheel::init();
    FeatureChassis::init();
    FeatureAdvSurface::init();

    Base::Console().Log("Automotive: types enregistrés\n");
}

} // namespace Automotive


// ─────────────────────────────────────────────────────────────────────────────
//  Point d'entrée Python :  import AutomotiveApp
// ─────────────────────────────────────────────────────────────────────────────

PyMOD_INIT_FUNC(AutomotiveApp)
{
    // Définition du module Python
    static PyModuleDef moduledef = {
        PyModuleDef_HEAD_INIT,
        "AutomotiveApp",                                    // nom
        "FreeCAD Automotive Workbench — module App (C++)", // docstring
        -1,
        nullptr   // méthodes — ajoutées dynamiquement
    };

    PyObject* mod = PyModule_Create(&moduledef);
    if (!mod)
        return nullptr;

    // Enregistrement des types C++ dans FreeCAD
    Automotive::registerTypes();

    // Version
    PyModule_AddStringConstant(mod, "__version__", "0.1.0");

    Base::Console().Log("Automotive: AutomotiveApp initialisé\n");
    return mod;
}
