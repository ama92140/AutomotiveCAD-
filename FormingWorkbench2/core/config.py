"""Preferences access. FreeCAD is imported lazily so this module loads headless."""

PATH = "User parameter:BaseApp/Preferences/Mod/FormingWorkbench2"


def _params():
    import FreeCAD as App
    return App.ParamGet(PATH)


def get(key, default=None):
    """Read a preference, inferring the type from ``default``."""
    p = _params()
    if isinstance(default, bool):
        return p.GetBool(key, default)
    if isinstance(default, int):
        return p.GetInt(key, default)
    if isinstance(default, float):
        return p.GetFloat(key, default)
    return p.GetString(key, "" if default is None else str(default))


def set_(key, value):
    """Write a preference."""
    p = _params()
    if isinstance(value, bool):
        p.SetBool(key, value)
    elif isinstance(value, int):
        p.SetInt(key, value)
    elif isinstance(value, float):
        p.SetFloat(key, value)
    else:
        p.SetString(key, str(value))


def plugin_directory():
    """Return the user-configured plugin directory ('' if unset)."""
    return get("PluginDirectory", "")
