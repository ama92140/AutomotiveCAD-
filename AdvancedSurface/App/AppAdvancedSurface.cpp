// SPDX-License-Identifier: LGPL-2.1-or-later

#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/Interpreter.h>
#include <Base/Parameter.h>
#include <Base/PyObjectBase.h>
#include "FeatureAdvSurface.h"

namespace AdvancedSurface
{
class Module: public Py::ExtensionModule<Module>
{
public:
    Module()
        : Py::ExtensionModule<Module>("AdvancedSurface")
    {
        initialize("This module is the AdvancedSurface module.");
    }
};

PyObject* initModule()
{
    FeatureAdvSurface::init();
    return Base::Interpreter().addModule(new Module);
}

}  // namespace AdvancedSurface

// Correction des erreurs: dclaration explicite du type de retour, static, et nommage correct
PyMOD_INIT_FUNC(AdvancedSurface)
{
    try {
        Base::Interpreter().runString("import Part");
    }
    catch (const Base::Exception& e) {
        PyErr_SetString(PyExc_ImportError, e.what());
        PyMOD_Return(nullptr);
    }

    PyObject* mod = AdvancedSurface::initModule();
    Base::Console().log("Loading AdvancedSurface module... done\n");
    PyMOD_Return(mod);
}
