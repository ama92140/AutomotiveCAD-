// SPDX-License-Identifier: LGPL-2.1-or-later
// src/Mod/AdvancedSurface/App/SurfaceBuilderRuled.h
// ─────────────────────────────────────────────────────────────────────────────
//  Surface réglée à partir de deux courbes directrices,
//  ou d'une courbe + projection sur une surface de référence.
//
//  Définition :
//   Une surface réglée S(u, t) est définie par des génératrices droites
//   reliant deux courbes C1(t) et C2(t) :
//     S(u, t) = (1 − u)·C1(t) + u·C2(t),   u ∈ [0, 1], t ∈ domaine
//
//  Modes disponibles :
//   - TWO_CURVES :
//       C1 et C2 explicitement fournies.
//       Construction via BRepFill_Generator (OCCT).
//
//   - CURVE_AND_REF_SURFACE :
//       C1 fournie + surface de référence.
//       C2 = projection de C1 sur la surface (BRepOffsetAPI_NormalProjection).
//       Construction via BRepFill_Generator.
//
//   - CURVE_AND_TRANSLATED :
//       C1 fournie + offset dans une direction.
//       C2 = C1 translatée d'une distance `offset` dans `direction`.
//       Construction via BRepFill_Generator.
// ─────────────────────────────────────────────────────────────────────────────

#ifndef ADVANCEDSURFACE_SURFACEBUILDERRULED_H
#define ADVANCEDSURFACE_SURFACEBUILDERRULED_H

#include "PreCompiled.h"

#include <TopoDS_Shape.hxx>
#include <TopoDS_Wire.hxx>
#include <gp_Dir.hxx>

namespace AdvancedSurface {

// ─────────────────────────────────────────────────────────────────────────────

/**
 * @brief Constructeur de surface réglée.
 *
 * Utilisation typique (deux courbes) :
 * @code
 *   SurfaceBuilderRuled::Inputs inp;
 *   inp.mode   = SurfaceBuilderRuled::Mode::TWO_CURVES;
 *   inp.curve1 = edge1;
 *   inp.curve2 = edge2;
 *   TopoDS_Shape result = SurfaceBuilderRuled::build(inp);
 * @endcode
 *
 * Utilisation typique (courbe + surface de référence) :
 * @code
 *   SurfaceBuilderRuled::Inputs inp;
 *   inp.mode       = SurfaceBuilderRuled::Mode::CURVE_AND_REF_SURFACE;
 *   inp.curve1     = spine;
 *   inp.refSurface = face;
 *   TopoDS_Shape result = SurfaceBuilderRuled::build(inp);
 * @endcode
 */
class SurfaceBuilderRuled
{
public:
    // ── Mode de construction ─────────────────────────────────────────────────
    enum class Mode {
        TWO_CURVES,              ///< C1 + C2 explicites
        CURVE_AND_REF_SURFACE,   ///< C1 + projection normale sur surface de réf.
        CURVE_AND_TRANSLATED     ///< C1 + C1 translatée d'un vecteur offset
    };

    // ── Paramètres d'entrée ──────────────────────────────────────────────────
    struct Inputs {
        Mode         mode;         ///< Mode de construction
        TopoDS_Shape curve1;       ///< Première courbe directrice (Edge ou Wire)
        TopoDS_Shape curve2;       ///< Deuxième courbe directrice (mode TWO_CURVES)
        TopoDS_Shape refSurface;   ///< Surface de référence (mode CURVE_AND_REF_SURFACE)

        // ── Mode CURVE_AND_TRANSLATED ──────────────────────────────────────
        gp_Dir       direction;    ///< Direction de la translation
        double       offset;       ///< Amplitude de la translation (mm)

        // ── Options de sortie ──────────────────────────────────────────────
        bool         makeSolid;    ///< Fermer les extrémités

        Inputs()
            : mode(Mode::TWO_CURVES)
            , direction(gp_Dir(0, 0, 1))
            , offset(30.0)
            , makeSolid(false)
        {}
    };

    // ── Interface publique ───────────────────────────────────────────────────

    /**
     * @brief Construit la surface réglée.
     * @return Shell résultant ; Null si échec.
     */
    static TopoDS_Shape build(const Inputs& inputs);

private:
    // ── Stratégies internes ──────────────────────────────────────────────────

    /// Mode TWO_CURVES — BRepFill_Generator sur deux wires.
    static TopoDS_Shape buildFromTwoCurves(
        const TopoDS_Shape& c1,
        const TopoDS_Shape& c2);

    /// Mode CURVE_AND_REF_SURFACE — projection + BRepFill_Generator.
    static TopoDS_Shape buildFromCurveAndSurface(
        const TopoDS_Shape& curve,
        const TopoDS_Shape& surface);

    /// Mode CURVE_AND_TRANSLATED — translation + BRepFill_Generator.
    static TopoDS_Shape buildFromCurveAndTranslation(
        const TopoDS_Shape& curve,
        const gp_Dir&       direction,
        double              offset);

    // ── Helpers ──────────────────────────────────────────────────────────────

    /**
     * @brief Projette un wire/edge sur une surface le long des normales.
     *        Utilise BRepOffsetAPI_NormalProjection.
     * @return Projection (Wire/Edge) ou Null si échec.
     */
    static TopoDS_Shape projectOnSurface(
        const TopoDS_Shape& curve,
        const TopoDS_Shape& surface);

    /**
     * @brief Convertit Edge/Wire en Wire (même fonction que dans Explicit).
     */
    static TopoDS_Wire toWire(const TopoDS_Shape& shape);

    /**
     * @brief Construit un shell réglé entre deux wires via BRepFill_Generator.
     *        Les wires doivent avoir le même sens de parcours.
     * @return Shell ou Null.
     */
    static TopoDS_Shape ruledShell(
        const TopoDS_Wire& w1,
        const TopoDS_Wire& w2);
};

} // namespace AdvancedSurface

#endif // ADVANCEDSURFACE_SURFACEBUILDERRULED_H
