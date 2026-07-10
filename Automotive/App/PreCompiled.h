// src/Mod/Automotive/App/PreCompiled.h
// ─────────────────────────────────────────────────────────────────────────────
//  Header précompilé (PCH) — App
//  Inclut les headers lourds stables (OCCT, Boost, Python, FreeCAD Base/App)
//  Doit correspondre exactement à ce qui est inclus dans PreCompiled.cpp
// ─────────────────────────────────────────────────────────────────────────────

#ifndef AUTOMOTIVE_APP_PRECOMPILED_H
#define AUTOMOTIVE_APP_PRECOMPILED_H

// ── Windows ───────────────────────────────────────────────────────────────────
#ifdef _WIN32
#  define WIN32_LEAN_AND_MEAN
#  define NOMINMAX
#  include <windows.h>
#endif

// ── Standard C++ ──────────────────────────────────────────────────────────────
#include <algorithm>
#include <cassert>
#include <cmath>
#include <functional>
#include <iostream>
#include <map>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

// ── Python (avant tout autre header FreeCAD/OCCT sur Windows) ────────────────
#ifndef slots  // conflit Qt/Python
#  define slots
#endif
#include <Python.h>

// ── FreeCAD Base ──────────────────────────────────────────────────────────────
#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Persistence.h>
#include <Base/Placement.h>
#include <Base/Vector3D.h>

// ── FreeCAD App ───────────────────────────────────────────────────────────────
#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/DocumentObjectGroup.h>
#include <App/FeaturePython.h>
#include <App/PropertyGeo.h>
#include <App/PropertyLinks.h>
#include <App/PropertyStandard.h>

// ── OCCT — noyau ─────────────────────────────────────────────────────────────
#include <BRep_Builder.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeWire.hxx>
#include <BRepBuilderAPI_MakeSolid.hxx>
#include <BRepPrimAPI_MakeCylinder.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRepAlgoAPI_Cut.hxx>
#include <BRepAlgoAPI_Fuse.hxx>
#include <GC_MakeArcOfCircle.hxx>
#include <Geom_Circle.hxx>
#include <GeomAPI_PointsToBSpline.hxx>
#include <gp_Ax1.hxx>
#include <gp_Ax2.hxx>
#include <gp_Circ.hxx>
#include <gp_Dir.hxx>
#include <gp_Pnt.hxx>
#include <gp_Vec.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Shape.hxx>
#include <TopExp_Explorer.hxx>

// ── Boost ────────────────────────────────────────────────────────────────────
#include <boost/filesystem.hpp>

// ── Macro export DLL ─────────────────────────────────────────────────────────
#ifdef _WIN32
#  ifdef AUTOMOTIVE_APP_EXPORT
#    define AutomotiveAppExport __declspec(dllexport)
#  else
#    define AutomotiveAppExport __declspec(dllimport)
#  endif
#else
#  define AutomotiveAppExport __attribute__((visibility("default")))
#endif

#endif // AUTOMOTIVE_APP_PRECOMPILED_H
