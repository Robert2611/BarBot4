from typing import Dict
from PyQt5 import QtWidgets
from barbot.logic import RecipeCollection, BarBot
from barbot.logic.config import PORT_COUNT, Ingredient
from barbot.logic.recipes import active_recipe_set
from .base import AdminView

SAVE = "Speichern"
NEXT = "Weiter: Pumpen füllen ›"


class Bottles(AdminView):
    """Flaschen (B-060, Positionen before): which ingredient is on which port. It reads as a
    list; tapping a port picks another ingredient, and only then 'Speichern' shows up in
    place of 'Weiter: Pumpen füllen'."""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)

        self._show_admin_page("Flaschen")
        self._add_summary()
        self._add_list_of_ports()
        self._save_button = self._add_button(SAVE, self._save, "PrimaryButton")
        self._next_button = self._add_button(NEXT, self._next)
        self._show_unsaved(False)

        self._add_dummy_widget_to_content()

    def _add_summary(self):
        row = QtWidgets.QWidget()
        row.setLayout(QtWidgets.QHBoxLayout())
        row.layout().setContentsMargins(4, 0, 4, 0)
        recipe_set = active_recipe_set(self.barbot_.config.recipe_set)
        if recipe_set is not None:
            row.layout().addWidget(QtWidgets.QLabel(f"Rezeptset: {recipe_set.name}"), 1)
        self._count_label = QtWidgets.QLabel()
        self._count_label.setProperty("class", "TileSubtitle")
        row.layout().addWidget(self._count_label)
        self._content.layout().addWidget(row)

    def _add_list_of_ports(self):
        table = QtWidgets.QWidget()
        table.setLayout(QtWidgets.QGridLayout())
        table.layout().setVerticalSpacing(6)
        self._content.layout().addWidget(table)
        self._ingredient_widgets = {}
        for i in range(PORT_COUNT):
            label = QtWidgets.QLabel(str(i + 1))
            label.setProperty("class", "PortNumber")
            table.layout().addWidget(label, i, 0)
            ingredient = self.barbot_.ports.ingredient_at_port(i)
            selector = self.combobox_ingredients(ingredient, only_normal=True)
            selector.setProperty("class", "PortRow")
            selector.setProperty("empty", "true" if ingredient is None else "false")
            selector.selection_changed.connect(self._changed)
            self._ingredient_widgets[i] = selector
            table.layout().addWidget(selector, i, 1)
        table.layout().setColumnStretch(1, 1)
        self._count_used()

    def _count_used(self):
        used = sum(1 for cb in self._ingredient_widgets.values() if cb.currentData() is not None)
        self._count_label.setText(f"{used} von {PORT_COUNT} belegt")

    def _changed(self, _):
        for selector in self._ingredient_widgets.values():
            selector.setProperty("empty", "true" if selector.currentData() is None else "false")
            selector.style().unpolish(selector)
            selector.style().polish(selector)
        self._count_used()
        self._show_unsaved(True)

    def _show_unsaved(self, unsaved: bool):
        self._save_button.setVisible(unsaved)
        self._next_button.setVisible(not unsaved)

    def _next(self):
        from .priming import Priming
        self._open(Priming)

    def _save(self):
        new_ports:Dict[int, Ingredient] = {}
        for port, cb in self._ingredient_widgets.items():
            new_ports[port] = cb.currentData()
        # check for duplicates
        not_none_entries = [
            ing.name
            for ing in new_ports.values()
            if ing is not None
        ]
        if len(not_none_entries) != len(set(not_none_entries)):
            self.show_message_trigger.emit(
                "Jede Zutat darf nur einer\n" +\
                "Position zugewiesen werden!"
            )
            return
        # update the ports list and save it
        self.barbot_.ports.update(new_ports)
        self.barbot_.ports.save()
        self._show_unsaved(False)
        self.show_message_trigger.emit("Flaschen wurden gespeichert.")
