Migration from Automotive to AdvancedSurface

Moved into AdvancedSurface/App:
- FeatureAdvSurface.cpp/.h
- SurfaceBuilderExplicit.cpp/.h
- SurfaceBuilderRuled.cpp/.h
- PreCompiled.h

Removed from Automotive:
- cmd_adv_surface.py
- cmd_adv_sweep.py
- adv_sweep_builder.py
- obj_adv_surface.py
- obj_adv_sweep.py
- adv_sweep_panel.py
- vp_adv_sweep.py
- FeatureAdvSurface / SurfaceBuilder* C++ files

The original Python sweep/surface stack from Automotive is kept under legacy_automotive/ as reference during refactoring.
