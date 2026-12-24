"""A tiny stand-in for PySide6 so page LOGIC (filters, selections) can be tested where Qt is not installed.

Only behaviour that the tests use is real (visibility, check state, text, combo items, signals); every other Qt call is a
no-op. It does not draw anything and says nothing about layout or appearance; those need the real Qt on Windows.
"""
import sys
import types


class _Signal:
    def __init__(self):
        self.slots = []

    def connect(self, fn):
        self.slots.append(fn)

    def emit(self, *a):
        import inspect
        for f in list(self.slots):          # like PySide6, pass only as many arguments as the slot accepts
            try:
                ps = inspect.signature(f).parameters.values()
                n = None if any(p.kind == p.VAR_POSITIONAL for p in ps) else len(
                    [p for p in ps if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)])
            except (TypeError, ValueError):
                n = None
            f(*(a if n is None else a[:n]))

    def __call__(self, *a, **k):          # also usable as a no-op method
        return None


class _Perm:
    """Enum-like placeholder: any attribute is another placeholder (Qt.Shape.NoFrame, Qt.AlignLeft ...)."""
    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return _Perm()

    def __or__(self, o):
        return self

    __ror__ = __or__


class _Meta(type):
    def __getattr__(cls, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return _Perm()


class Base(metaclass=_Meta):
    def __init__(self, *a, **k):
        self._sig = {}
        self._visible = True
        self._text = a[0] if a and isinstance(a[0], str) else ""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        sig = self.__dict__.setdefault("_sig", {})
        if name in sig:
            return sig[name]
        if name in ("toggled", "clicked", "textChanged", "valueChanged", "currentTextChanged", "currentIndexChanged",
                    "stateChanged", "triggered"):
            sig[name] = _Signal()
            return sig[name]
        return lambda *a, **k: None

    def setVisible(self, v):
        self._visible = bool(v)

    def isVisible(self):
        return self._visible

    def setText(self, t):
        self._text = t
        if "textChanged" in self.__dict__.get("_sig", {}):
            self._sig["textChanged"].emit(t)

    def text(self):
        return self._text


class QCheckBox(Base):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._checked = False

    def isChecked(self):
        return self._checked

    def setChecked(self, v):
        v = bool(v)
        if v != self._checked:
            self._checked = v
            if not self.__dict__.get("_blocked"):
                self.toggled.emit(v)

    def blockSignals(self, b):
        self._blocked = b


class QRadioButton(QCheckBox):
    pass


class QLineEdit(Base):
    def setText(self, t):
        self._text = t
        self.textChanged.emit(t)

    def blockSignals(self, b):
        pass


class _Spin(Base):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._v = 0.0

    def setValue(self, v):
        self._v = v
        if not self.__dict__.get("_blocked"):
            self.valueChanged.emit(v)

    def value(self):
        return self._v

    def blockSignals(self, b):
        self._blocked = b


class QComboBox(Base):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._items, self._i, self._blocked = [], -1, False

    def addItem(self, text, data=None):
        self._items.append((text, data))
        if self._i < 0:
            self._i = 0

    def addItems(self, texts):
        for t in texts:
            self.addItem(t)

    def currentText(self):
        return self._items[self._i][0] if self._i >= 0 else ""

    def currentData(self):
        return self._items[self._i][1] if self._i >= 0 else None

    def setCurrentText(self, t):
        for i, (x, _d) in enumerate(self._items):
            if x == t:
                self._i = i
                if not self._blocked:
                    self.currentTextChanged.emit(t)

    def setCurrentIndex(self, i):
        self._i = i

    def findData(self, d):
        return next((i for i, (_t, x) in enumerate(self._items) if x == d), -1)

    def blockSignals(self, b):
        self._blocked = b


class QTabWidget(Base):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.titles = []

    def addTab(self, w, title):
        self.titles.append(title)

    def setTabText(self, i, t):
        self.titles[i] = t


def install():
    if "PySide6.QtWidgets" in sys.modules and not getattr(sys.modules["PySide6.QtWidgets"], "_is_fake", False):
        return False

    class Mod(types.ModuleType):
        _is_fake = True

        def __getattr__(self, n):
            if n.startswith("__"):
                raise AttributeError(n)
            cls = _Meta(n, (Base,), {})
            setattr(self, n, cls)
            return cls

    core, gui, wid = Mod("PySide6.QtCore"), Mod("PySide6.QtGui"), Mod("PySide6.QtWidgets")
    for name, cls in (("QCheckBox", QCheckBox), ("QRadioButton", QRadioButton), ("QLineEdit", QLineEdit),
                      ("QComboBox", QComboBox), ("QTabWidget", QTabWidget), ("QDoubleSpinBox", _Spin), ("QSpinBox", _Spin)):
        setattr(wid, name, cls)
    core.Signal = lambda *a, **k: _Signal()
    core.Qt = _Perm()
    top = types.ModuleType("PySide6")
    top.QtCore, top.QtGui, top.QtWidgets = core, gui, wid
    sys.modules.update({"PySide6": top, "PySide6.QtCore": core, "PySide6.QtGui": gui, "PySide6.QtWidgets": wid})
    return True
