from PyQt5 import QtWidgets, QtCore, sip
from barbot.logic import RecipeCollection, BarBot
from ...common import engrave, set_no_spacing
from ..base import View

class UserView(View):
    """Base class for all user views"""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)

        from .list_recipes import ListRecipes
        from .recipe_new_or_edit import RecipeNewOrEdit
        from .single_ingredient import SingleIngredient
        from .statistics import Statistics

        self.navigation_items = [
            ["Liste", ListRecipes],
            ["Neu", RecipeNewOrEdit],
            ["Nachschlag", SingleIngredient],
            ["Statistik", Statistics],
        ]
        self.setLayout(QtWidgets.QVBoxLayout())
        set_no_spacing(self.layout())

        self.__add_header()
        self.__add_navigation()

        content_wrapper = QtWidgets.QWidget()
        self.layout().addWidget(content_wrapper, 1)
        content_wrapper.setLayout(QtWidgets.QGridLayout())
        set_no_spacing(content_wrapper.layout())

        self.__add_fixed_content_to(content_wrapper)
        self.__add_scroller_and_content_to(content_wrapper)

    def __add_scroller_and_content_to(self, content_wrapper):
        scroller = QtWidgets.QScrollArea()
        scroller.setProperty("class", "ContentScroller")
        scroller.setWidgetResizable(True)
        scroller.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        content_wrapper.layout().addWidget(scroller)

        QtWidgets.QScroller.grabGesture(
            scroller.viewport(),
            QtWidgets.QScroller.LeftMouseButtonGesture
        )

        self._content = QtWidgets.QWidget()
        self._content.setProperty("class", "IdleContent")
        scroller.setWidget(self._content)
        _FixedAreaWatcher(self._fixed_content, scroller)

    def __add_fixed_content_to(self, content_wrapper):
        self._fixed_content = QtWidgets.QWidget()
        content_wrapper.layout().addWidget(self._fixed_content)

    def has_fixed_area(self) -> bool:
        """Whether the part above the scrolled content is shown, with the edge below it"""
        return not self._fixed_content.isHidden()

    def __add_header(self):
        self.header = QtWidgets.QWidget()
        self.layout().addWidget(self.header)

    def __add_navigation(self):
        self.navigation = QtWidgets.QWidget()
        self.navigation.setProperty("class", "Navigation")
        self.layout().addWidget(self.navigation)
        self.navigation.setLayout(QtWidgets.QHBoxLayout())

        self._navigation_buttons = {}
        for text, _class in self.navigation_items:
            button = QtWidgets.QPushButton(text)
            button.setProperty("class", "NavButton")
            engrave(button)
            def btn_click(_, c=_class):
                return self.switch_view_trigger.emit(c(self.barbot_, self.recipes))
            button.clicked.connect(btn_click)
            self.navigation.layout().addWidget(button, 1)
            self._navigation_buttons[_class] = button
        self._set_current_navigation_item(type(self))

    def _set_current_navigation_item(self, view_class):
        """Mark the navigation button of this view class as the page shown,
        or none if the class isn't in the navigation (None: none at all)"""
        for _class, button in self._navigation_buttons.items():
            button.setProperty("active", "true" if _class is view_class else "false")
            # the stylesheet depends on the property, so apply it again
            button.style().unpolish(button)
            button.style().polish(button)

    def current_navigation_item(self):
        """The view class whose navigation button is marked as the page shown, or None"""
        for _class, button in self._navigation_buttons.items():
            if button.property("active") == "true":
                return _class
        return None

    def _add_title_to_fixed_content(self, title_name):
        title = QtWidgets.QLabel(title_name)
        title.setProperty("class", "Headline")
        self._fixed_content.layout().setAlignment(title, QtCore.Qt.AlignTop)
        self._fixed_content.layout().addWidget(title)

    def _add_dummy_widget_to_content(self):
        self._content.layout().addWidget(QtWidgets.QWidget(), 1)


class _FixedAreaWatcher(QtCore.QObject):
    """Shows the fixed area above the scrolled content, and the edge between them, only while
    the area holds something: an empty one left a gap and a line under the navigation.

    A child of the area that holds the area and the scroller, never the view: a view held by
    a child's Python object is freed by the garbage collector, which can crash Qt (B-047)."""

    def __init__(self, fixed_area: QtWidgets.QWidget, scroller: QtWidgets.QScrollArea):
        super().__init__(fixed_area)
        self._fixed_area = fixed_area
        self._scroller = scroller
        fixed_area.installEventFilter(self)
        self.update()

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:  # pylint: disable=invalid-name
        """Look again whenever a widget is added, removed, shown or hidden in the area"""
        if event.type() in (QtCore.QEvent.ChildAdded, QtCore.QEvent.ChildRemoved, QtCore.QEvent.LayoutRequest) \
                and not sip.isdeleted(self._fixed_area):  # its children go while it is deleted
            self.update()
        return False

    def update(self):
        """Show the area and the edge if a widget in it is shown"""
        used = any(isinstance(child, QtWidgets.QWidget) and not child.isHidden()
                   for child in self._fixed_area.children())
        self._fixed_area.setVisible(used)
        edge = "true" if used else "false"
        if self._scroller.property("fixedAbove") != edge:
            self._scroller.setProperty("fixedAbove", edge)
            self._scroller.style().unpolish(self._scroller)
            self._scroller.style().polish(self._scroller)
