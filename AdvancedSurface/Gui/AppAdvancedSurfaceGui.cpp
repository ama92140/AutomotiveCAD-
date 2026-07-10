// SPDX-License-Identifier: LGPL-2.1-or-later

#include <Base/Console.h>
#include <Base/Interpreter.h>
#include <Base/PyObjectBase.h>
#include <Gui/Application.h>

namespace AdvancedSurfaceGui
{
class Module: public Py::ExtensionModule<Module>
{
public:
    Module()
        : Py::ExtensionModule<Module>("AdvancedSurfaceGui")
    {
        initialize("This module is the AdvancedSurfaceGui module.");
    }
};

PyObject* initModule()
{
    return Base::Interpreter().addModule(new Module);
}

}  // namespace AdvancedSurfaceGui

PyMOD_INIT_FUNC(AdvancedSurfaceGui)
{
    if (!Gui::Application::Instance) {
        PyErr_SetString(PyExc_ImportError, "Cannot load Gui module in console application.");
        PyMOD_Return(nullptr);
    }

    Base::Interpreter().runString("import AdvancedSurface");
    Base::Interpreter().runString("import PartGui");

    PyObject* mod = AdvancedSurfaceGui::initModule();
    Base::Console().log("Loading GUI of AdvancedSurface module... done\n");
    PyMOD_Return(mod);
}
