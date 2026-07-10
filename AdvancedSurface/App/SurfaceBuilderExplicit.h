// SPDX-License-Identifier: LGPL-2.1-or-later
// src/Mod/AdvancedSurface/App/SurfaceBuilderExplicit.h
// ─────────────────────────────────────────────────────────────────────────────
//  Surface explicite à partir d'une courbe spine + surface de référence.
//
//  Algorithme :
//   1. Discrétisation de la spine en N sections.
//   2. À chaque point P_i : tangente T_i sur la spine,
//      normale N_i à la surface de référence (par projection de P_i).
//   3. Le profil est positionné dans le repère (T_i⊥N_i, N_i, T_i×N_i) au
//      point P_i. Si aucun profil fourni, un segment de longueur profileLength
//      est créé dans la direction N_i.
//   4. BRepOffsetAPI_ThruSections lisse l'ensemble des sections.
//
//  Deux stratégies de construction :
//   - PIPE_SHELL : BRepOffsetAPI_MakePipeShell avec BRepFill_ContactOnSurface
//                  (optimal, nécessite que la spine soit sur la surface).
//   - THRU_SECTIONS : sections générées et lissées manuellement (robuste).
// ─────────────────────────────────────────────────────────────────────────────

#ifndef ADVANCEDSURFACE_SURFACEBUILDEREXPLICIT_H
#define ADVANCEDSURFACE_SURFACEBUILDEREXPLICIT_H

#include "PreCompiled.h"

// OCCT topology
#include <TopoDS_Shape.hxx>
#include <TopoDS_Wire.hxx>
#include <TopoDS_Face.hxx>

// OCCT geometry
#include <gp_Pnt.hxx>
#include <gp_Vec.hxx>
#include <gp_Dir.hxx>
#include <gp_Ax3.hxx>

// Handle
#include <Geom_Surface.hxx>
#include <Standard_Handle.hxx>

namespace AdvancedSurface {

// ─────────────────────────────────────────────────────────────────────────────

/**
 * @brief Constructeur de surface explicite (spine + surface de référence).
 *
 * Utilisation typique :
 * @code
 *   SurfaceBuilderExplicit::Inputs inp;
 *   inp.spine        = myEdge;
 *   inp.refSurface   = myFace;
 *   inp.profileLength = 30.0;
 *   inp.nSections    = 24;
 *   TopoDS_Shape result = SurfaceBuilderExplicit::build(inp);
 * @endcode
 */
class SurfaceBuilderExplicit
{
public:
    // ── Stratégie de construction ────────────────────────────────────────────
    enum class Strategy {
        AUTO,           ///< essaie PipeShell, repli sur ThruSections
        PIPE_SHELL,     ///< BRepOffsetAPI_MakePipeShell (ContactOnSurface)
        THRU_SECTIONS   ///< ThruSections manuel — plus robuste
    };

    // ── Paramètres d'entrée ──────────────────────────────────────────────────
    struct Inputs {
        TopoDS_Shape spine;          ///< Edge ou Wire directrice
        TopoDS_Shape refSurface;     ///< Face ou Shell de référence
        TopoDS_Shape profile;        ///< Edge ou Wire profil (optionnel)

        int      nSections;          ///< Nombre de sections (>= 2), défaut 20
        double   profileLength;      ///< Longueur profil auto (mm), défaut 30
        bool     makeSolid;          ///< Fermer les extrémités
        bool     ruled;              ///< ThruSections en mode ruled (bilinéaire)
        Strategy strategy;           ///< Stratégie de construction

        Inputs()
            : nSections(20)
            , profileLength(30.0)
            , makeSolid(false)
            , ruled(false)
            , strategy(Strategy::AUTO)
        {}
    };

    // ── Interface publique ───────────────────────────────────────────────────

    /**
     * @brief Construit la surface explicite.
     * @return Shell ou Face résultant ; Null si échec.
     */
    static TopoDS_Shape build(const Inputs& inputs);

private:
    // ── Stratégies internes ──────────────────────────────────────────────────

    /// Tente BRepOffsetAPI_MakePipeShell avec BRepFill_ContactOnSurface.
    static TopoDS_Shape buildViaPipeShell(const Inputs& inp);

    /// Construction section par section + ThruSections.
    static TopoDS_Shape buildViaThruSections(const Inputs& inp);

    // ── Helpers géométriques ─────────────────────────────────────────────────

    /**
     * @brief Positionne un profil au point P dans le repère (xdir, ydir, zdir).
     *
     * Le profil source doit être dans le plan XOY à l'origine, avec X = axe
     * du profil (direction longitudinale du profil).
     * Si profile est Null, un segment de longueur `length` le long de zdir est
     * créé (aller-retour centré sur P).
     *
     * @return Wire positionné ou Null.
     */
    static TopoDS_Wire positionProfile(
        const TopoDS_Shape& profile,
        const gp_Pnt&       P,
        const gp_Dir&       tangent,   ///< direction le long de la spine
        const gp_Dir&       normal,    ///< normale à la surface de référence
        double              length);

    /**
     * @brief Crée un segment wire de longueur `length` centré en P, direction dir.
     */
    static TopoDS_Wire makeSegmentWire(
        const gp_Pnt& P,
        const gp_Dir& dir,
        double        length);

    /**
     * @brief Projette P sur la surface et retourne la normale au point projeté.
     * @param surf   Surface géométrique (Handle)
     * @param P      Point à projeter
     * @param[out] N Normale calculée (normalisée)
     * @return true si la projection a réussi
     */
    static bool projectAndGetNormal(
        const Handle(Geom_Surface)& surf,
        const gp_Pnt&               P,
        gp_Vec&                     N);

    /**
     * @brief Extrait la première face d'une shape.
     * @return Face ou shape Null si aucune face.
     */
    static TopoDS_Face firstFace(const TopoDS_Shape& shape);

    /**
     * @brief Convertit une shape en Wire (Edge → Wire, Wire → Wire).
     * @return Wire ou Null.
     */
    static TopoDS_Wire toWire(const TopoDS_Shape& shape);
};

} // namespace AdvancedSurface

#endif // ADVANCEDSURFACE_SURFACEBUILDEREXPLICIT_H
