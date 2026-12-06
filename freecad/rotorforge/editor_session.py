"""One active RotorForge editor, without sharing either editor's state."""
_owner=None
_dialog=None

def begin(owner):
    global _owner
    if _owner is not None:
        if _dialog is not None:
            _dialog.raise_();_dialog.activateWindow()
        return False
    _owner=owner
    return True

def attach(owner,dialog):
    global _dialog
    if _owner!=owner:raise RuntimeError('RotorForge editor session is not owned by this editor')
    _dialog=dialog

def end(owner):
    global _owner,_dialog
    if _owner==owner:_owner=None;_dialog=None
