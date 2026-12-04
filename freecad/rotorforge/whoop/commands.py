"""Command adapters. Original modular command instances remain untouched."""
import FreeCAD as App
import FreeCADGui as Gui
from ..paths import icon_path
from .document import resolve

class NewCommand:
    def GetResources(self):return {'Pixmap':icon_path('toolbar-new-whoop.svg'),'MenuText':'New Whoop / Cinewhoop…','ToolTip':'Design an independent fully printed Whoop / Cinewhoop frame'}
    def Activated(self):
        from .editor import show_editor
        show_editor()

class RoutedCommand:
    def __init__(self,original,kind):self.original=original;self.kind=kind
    def GetResources(self):return self.original.GetResources()
    def IsActive(self):return self.original.IsActive()
    def Activated(self):
        from ..gui import report_error,QtWidgets
        try:
            settings=resolve(Gui.Selection.getSelection(),App.ActiveDocument)
            if settings is None:return self.original.Activated()
            if self.kind=='edit':
                from .editor import show_editor
                return show_editor(settings)
            if self.kind=='references':
                from .document import toggle_references
                return toggle_references(settings)
            if self.kind=='hardware':
                from .editor import hardware_dialog
                return hardware_dialog(settings)
            if self.kind=='export':
                from .editor import export_dialog
                return export_dialog(settings)
            if self.kind=='render':
                return self.original.Activated(settings)
            QtWidgets.QMessageBox.information(Gui.getMainWindow(),'RotorForge Whoop','This shared service is not available for Whoop frames. Use the existing modular editor for this service.')
        except Exception as exc:report_error(exc)


def register():
    from ..gui import NewCommand as ModularNew,EditCommand,ExportCommand,ReferencesCommand,FrontViewCommand,HelpCommand
    from ..render_studio import RenderCommand
    from ..hardware_gui import HardwareCommand
    commands=[('RotorForge_NewFrame',ModularNew()),('RotorForge_NewWhoop',NewCommand()),
              ('RotorForge_EditFrame',RoutedCommand(EditCommand(),'edit')),
              ('RotorForge_ExportFrame',RoutedCommand(ExportCommand(),'export')),
              ('RotorForge_RenderStudio',RoutedCommand(RenderCommand(),'render')),
              ('RotorForge_References',RoutedCommand(ReferencesCommand(),'references')),
              ('RotorForge_HardwareReferences',RoutedCommand(HardwareCommand(),'hardware')),
              ('RotorForge_FrontView',FrontViewCommand()),('RotorForge_Help',HelpCommand())]
    for name,command in commands:Gui.addCommand(name,command)
    return [name for name,command in commands]
