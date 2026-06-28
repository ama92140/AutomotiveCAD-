# AdvancedSurface baseline

## Scope
Runtime scope is limited to `AdvancedSurface/` plus root tests and `run_freecad_tests.py`. `AdvancedSurface/legacy_automotive/` remains reference-only and is not part of the active runtime path.

## Architecture split
- **GUI commands**: `AdvancedSurfaceCommands.py`
- **Task Panels**: `TaskPanel*.py`
- **FeaturePython / C++ document objects**: `AdvancedSurfaceFeatures.py`, `SweepFeature.py`, `OffsetSurfaceFeature.py`, `BlendSurfaceFeature.py`, `FillFeature.py`, `ThroughCurvesFeature.py`
- **Deterministic kernel helpers**: `advanced_surface_core/*`, `advanced_surface_services/*`
- **Validation**: `advanced_surface_core/validation.py`

## Shared operation result
All stabilized operations use a structured result with fields:
- `success`
- `shape`
- `warnings`
- `errors`
- `metrics`
- `validation_status`

Minimum validation recorded:
- non-null shape
- expected type
- valid BREP
- face / edge / wire counts
- bounding box
- area
- volume when relevant

## Command baselines

### AdvancedSurface_Loft
- **Inputs**: `Sections`, `Solid`
- **Persistent properties**: `Sections`, `Solid`, structured result properties
- **Algorithm used**: `Part.makeLoft` from ordered section wires
- **OCCT/FreeCAD deps**: Part workbench loft wrapper, BREP validation
- **Modes**: surface / solid via `Solid`
- **Limits**: needs at least 2 valid sections; each selection must resolve to a wire-like shape
- **Known errors**: invalid section reference, disconnected edges, null loft result
- **Validation criteria**: shell/solid/compound/face, valid BREP, counts, bbox, area, volume for solids

### AdvancedSurface_Sweep
- **Inputs**: `Guide1`, `Guide2`, `Guide3`, `Profile`, `RefSurface`, dimensional params
- **Persistent properties**: existing sweep properties preserved (`SweepMode`, `Guide1..3`, `Profile`, `RefSurface`, `Length1`, `Length2`, `DraftAngle`, `DraftDirection`, `Radius`, `NSamples`, `Frenet`, `Solid`, `ScaleProfile`, `Transition`) plus structured result properties
- **Algorithm used**: existing Python sweep implementations per mode, then shared validation pass
- **OCCT/FreeCAD deps**: `Wire.makePipeShell`, `Part.makeRuledSurface`, loft/arc sampling helpers
- **Modes**: 11 preserved modes in `SWEEP_MODES`
- **Limits**: mode-specific input completeness; sampling-based circular modes depend on discretization quality
- **Known errors**: missing guide/profile, null shape after recompute, unsupported/degenerate source geometry
- **Validation criteria**: shell/solid/face/compound, valid BREP, counts, bbox, area, volume when `Solid`

### AdvancedSurface_Fill
- **Inputs**: ordered contour edges, optional tangent faces, continuity order per edge
- **Persistent properties**: `BoundaryEdges`, `BoundaryFaces`, `BoundaryOrder`, structured result properties
- **Algorithm used**: `Surface::Filling` / `BRepFill_Filling`; panel normalizes and sorts contour inputs
- **OCCT/FreeCAD deps**: Surface workbench object `Surface::Filling`
- **Modes**: G0 / G1 / G2 edge continuity
- **Limits**: contour should be consecutive and closed; G1/G2 require tangent faces from the same parent object
- **Known errors**: open contour, non-consecutive edges, downgraded continuity without tangent face, null result from Surface backend
- **Validation criteria**: face/shell/solid/compound, valid BREP, counts, bbox, area

### AdvancedSurface_ThroughCurves
- **Inputs**: ordered section edges
- **Persistent properties**: `NSections`, structured result properties
- **Algorithm used**: `Surface::Sections` / `GeomFill_NSections`; panel can auto-create reversed helper edges inside a transaction
- **OCCT/FreeCAD deps**: Surface workbench object `Surface::Sections`
- **Modes**: ordered section list with orientation correction
- **Limits**: requires at least 2 edge sections; wires must be exploded to single edges
- **Known errors**: incompatible section directions, closed/degenerate edges, helper edge side effects if canceled outside transaction
- **Validation criteria**: face/shell/solid/compound, valid BREP, counts, bbox, area

### AdvancedSurface_Offset
- **Inputs**: `SourceSurface`, `Distance`, `BothSides`
- **Persistent properties**: `SourceSurface`, `Distance`, `BothSides`, structured result properties
- **Algorithm used**: `makeOffsetShape`, with face-to-shell fallback
- **OCCT/FreeCAD deps**: Part offset wrapper / BRepOffset
- **Modes**: one-side offset, two-side compound offset
- **Limits**: depends on offsetability of the input face/shell; self-intersections are backend-limited
- **Known errors**: missing source surface, null offset, offset backend failure
- **Validation criteria**: face/shell/solid/compound, valid BREP, counts, bbox, area, volume for two-side compounds when available

### AdvancedSurface_Blend
- **Inputs**: `Curve1`, `Support1`, `Continuity1`, `Curve2`, `Support2`, `Continuity2`, `Tension`, `NSamples`
- **Persistent properties**: all existing blend properties preserved plus structured result properties
- **Algorithm used**: sampled transverse Bézier sections lofted into a blend surface
- **OCCT/FreeCAD deps**: Part Bézier curve, loft, optional support normal estimation
- **Modes**: G0 / G1 per side
- **Limits**: depends on sampling quality and support normal lookup; no G2 mode
- **Known errors**: missing curves, too few valid sections, null loft result
- **Validation criteria**: shell/face/compound, valid BREP, counts, bbox, area

### AdvancedSurface_ConstructionPoint
- **Inputs**: GUI-only fallback, no active geometry kernel in this mission
- **Persistent properties**: none added in this mission
- **Algorithm used**: none; explicit degraded-mode warning if Automotive dependency is absent
- **OCCT/FreeCAD deps**: FreeCADGui dialog only
- **Modes**: degraded informational fallback
- **Limits**: non-blocking placeholder only
- **Known errors**: Automotive implementation absent
- **Validation criteria**: workbench still loads; command emits explicit warning instead of breaking initialization

### AdvancedSurface_ConstructionLine
- **Inputs**: GUI-only fallback, no active geometry kernel in this mission
- **Persistent properties**: none added in this mission
- **Algorithm used**: none; explicit degraded-mode warning if Automotive dependency is absent
- **OCCT/FreeCAD deps**: FreeCADGui dialog only
- **Modes**: degraded informational fallback
- **Limits**: non-blocking placeholder only
- **Known errors**: Automotive implementation absent
- **Validation criteria**: workbench still loads; command emits explicit warning instead of breaking initialization

## Transaction baseline
Task panels now open a document transaction on entry and commit or abort on accept/reject respectively. Cancel also removes pristine transient objects where the prior behavior expected cleanup.

## Windows verification command
See `run_freecad_tests.py` for the exact `FreeCADCmd.exe` invocation and the check list for command registration, object creation, simple geometry, recompute/BREP checks, and Undo/Redo.
