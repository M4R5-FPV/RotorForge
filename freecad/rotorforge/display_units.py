"""RotorForge display units. Qt's stored values, ranges and signals stay in mm."""
import math
try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:
    try:
        from PySide2 import QtCore, QtGui, QtWidgets
    except ImportError:
        from PySide6 import QtCore, QtGui, QtWidgets

MM_PER_INCH = 25.4
PREFERENCE_PATH = 'User parameter:BaseApp/Preferences/Mod/RotorForge'


def preferred_inches():
    import FreeCAD as App
    return App.ParamGet(PREFERENCE_PATH).GetString('DisplayUnits', 'mm') == 'in'


def save_preference(inches):
    import FreeCAD as App
    App.ParamGet(PREFERENCE_PATH).SetString('DisplayUnits', 'in' if inches else 'mm')


def number(mm, inches=False, metric_format='g'):
    if not inches:
        return format(mm, metric_format)
    result = f'{mm / MM_PER_INCH:.5f}'.rstrip('0').rstrip('.')
    return '0' if result == '-0' else result


def length(mm, inches=False, metric_format='g'):
    return number(mm, inches, metric_format) + (' in' if inches else ' mm')


class LengthDisplaySpinBox(QtWidgets.QDoubleSpinBox):
    """Only the presentation and parsing change; all callers still use mm.

    Retain the original native precision, range, step and valueChanged signal.
    Two extra decimal places in inches suffice for lossless display round trips.
    Non-length widgets using this class keep Qt's ordinary behaviour.
    """
    def __init__(self, *args, **kwargs):
        self._inches = False
        super().__init__(*args, **kwargs)

    def set_inches(self, inches):
        inches = bool(inches)
        if self._inches == inches or self.suffix() not in (' mm', ' in'):
            return
        value = self.value()
        was_blocked = self.blockSignals(True)
        edit = self.lineEdit()
        edit_blocked = edit.blockSignals(True)
        try:
            self._inches = inches
            self.setSuffix(' in' if inches else ' mm')
            self.setValue(value)
            # setValue(same value) is allowed to skip updating the editor.
            edit.setText(self.prefix() + self.textFromValue(value) + self.suffix())
        finally:
            edit.blockSignals(edit_blocked)
            self.blockSignals(was_blocked)
        self.updateGeometry()

    def textFromValue(self, value):
        if not getattr(self, '_inches', False):
            return super().textFromValue(value)
        return self.locale().toString(value / MM_PER_INCH, 'f', self.decimals() + 2)

    def _number_text(self, text):
        prefix, suffix = self.prefix(), self.suffix()
        if prefix and text.startswith(prefix):
            text = text[len(prefix):]
        if suffix and text.endswith(suffix):
            text = text[:-len(suffix)]
        return text.strip()

    def valueFromText(self, text):
        if not getattr(self, '_inches', False):
            return super().valueFromText(text)
        value, ok = self.locale().toDouble(self._number_text(text))
        if not ok or not math.isfinite(value):
            return self.value()
        mm = round(value * MM_PER_INCH, self.decimals())
        return max(self.minimum(), min(self.maximum(), mm))

    def validate(self, text, pos):
        if not getattr(self, '_inches', False):
            return super().validate(text, pos)
        validator = QtGui.QValidator
        raw = self._number_text(text)
        locale = self.locale()
        decimal = str(locale.decimalPoint())
        if raw in ('', '+', '-', decimal, '+' + decimal, '-' + decimal):
            return validator.Intermediate, text, pos
        if 'e' in raw.lower():
            return validator.Invalid, text, pos
        if decimal in raw and len(raw.rsplit(decimal, 1)[1]) > self.decimals() + 2:
            return validator.Invalid, text, pos
        value, ok = locale.toDouble(raw)
        if not ok or not math.isfinite(value):
            return validator.Invalid, text, pos
        # Allow the last displayed decimal to straddle the exact mm limit.
        tolerance = MM_PER_INCH * .5 * 10 ** -(self.decimals() + 2) + 1e-10
        mm = value * MM_PER_INCH
        state = validator.Acceptable if self.minimum() - tolerance <= mm <= self.maximum() + tolerance else validator.Intermediate
        return state, text, pos
