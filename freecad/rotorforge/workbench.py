"""Workbench class in a normal module, independent of InitGui's exec namespace."""
from .paths import icon_path
import FreeCADGui as Gui
from .coin_support import initialize_coin


class RotorForgeWorkbench(Gui.Workbench):
    MenuText = "RotorForge"
    ToolTip = "Drone Frame Editor — parametric frames and manufacturing profiles"
    Icon = icon_path()

    def Initialize(self):
        initialize_coin()
        from .whoop.commands import register
        commands = register()
        self.appendToolbar("RotorForge", commands)
        self.appendMenu("RotorForge", commands)

    def GetClassName(self):
        return "Gui::PythonWorkbench"
