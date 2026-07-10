// src/Mod/Automotive/Gui/PreCompiled.h
// Header précompilé — Gui
// ─────────────────────────────────────────────────────────────────────────────

#ifndef AUTOMOTIVE_GUI_PRECOMPILED_H
#define AUTOMOTIVE_GUI_PRECOMPILED_H

#ifdef _WIN32
#  define WIN32_LEAN_AND_MEAN
#  define NOMINMAX
#  include <windows.h>
#endif

// Standard
#include <algorithm>
#include <cassert>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <vector>

// Python — toujours en premier sur Windows
#ifndef slots
#  define slots
#endif
#include <Python.h>

// Qt
#include <QAction>
#include <QIcon>
#include <QMenu>
#include <QObject>
#include <QString>
#include <QWidget>

// FreeCAD Base
#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/Vector3D.h>
#include <Base/Placement.h>

// FreeCAD App
#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/PropertyStandard.h>
#include <App/PropertyUnits.h>

// FreeCAD Gui
#include <Gui/Application.h>
#include <Gui/Command.h>
#include <Gui/Control.h>
#include <Gui/Document.h>
#include <Gui/MainWindow.h>
#include <Gui/ViewProviderGeometryObject.h>

// Coin3D / Open Inventor
#include <Inventor/SbColor.h>
#include <Inventor/nodes/SoCoordinate3.h>
#include <Inventor/nodes/SoDrawStyle.h>
#include <Inventor/nodes/SoIndexedFaceSet.h>
#include <Inventor/nodes/SoIndexedLineSet.h>
#include <Inventor/nodes/SoLightModel.h>
#include <Inventor/nodes/SoMaterial.h>
#include <Inventor/nodes/SoSeparator.h>
#include <Inventor/nodes/SoShapeHints.h>
#include <Inventor/nodes/SoSphere.h>
#include <Inventor/nodes/SoTransform.h>
#include <Inventor/nodes/SoTranslation.h>
#include <Inventor/switches/SoSwitch.h>

// OCCT (minimal côté Gui)
#include <TopoDS_Shape.hxx>

// Macro export
#ifdef _WIN32
#  ifdef AUTOMOTIVE_GUI_EXPORT
#    define AutomotiveGuiExport __declspec(dllexport)
#  else
#    define AutomotiveGuiExport __declspec(dllimport)
#  endif
#else
#  define AutomotiveGuiExport __attribute__((visibility("default")))
#endif

#endif // AUTOMOTIVE_GUI_PRECOMPILED_H
