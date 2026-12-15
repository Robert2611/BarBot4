from typing import Optional
from PyQt5 import QtWidgets, QtCore
from barbot.logic import RecipeCollection, BarBot
from barbot.logic.recipes import RecipeSet, active_recipe_set, get_recipe_sets, plan_ports, port_swaps
from .base import AdminView


class RecipeSets(AdminView):
    """Choose the recipe set: it puts the set's ingredients on the ports and
    shows its recipes (B-049)"""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)

        self._sets = get_recipe_sets()
        self._page: Optional[QtWidgets.QWidget] = None

        self._show_admin_page("Rezeptset")
        self._show_list()

    def _replace_page(self) -> QtWidgets.QWidget:
        if self._page is not None:
            self._page.setParent(None)
        self._page = QtWidgets.QWidget()
        self._page.setLayout(QtWidgets.QVBoxLayout())
        self._content.layout().addWidget(self._page, 1)
        return self._page

    def _show_list(self):
        page = self._replace_page()
        # the set really in use: an unknown one in the config falls back to the default
        in_use = active_recipe_set(self.barbot_.config.recipe_set)
        for recipe_set in self._sets:
            active = in_use is not None and recipe_set.identifier == in_use.identifier
            button = QtWidgets.QPushButton(f"{recipe_set.name} (aktiv)" if active else recipe_set.name)
            button.clicked.connect(lambda _, s=recipe_set: self._show_details(s))
            page.layout().addWidget(button)
            description = QtWidgets.QLabel(recipe_set.description)
            description.setWordWrap(True)
            page.layout().addWidget(description)
        # the next step of the party evening (B-059): the bottles for the set
        next_button = QtWidgets.QPushButton("Weiter: Flaschen ›")
        next_button.clicked.connect(self._next)
        page.layout().addWidget(next_button)
        page.layout().addWidget(QtWidgets.QWidget(), 1)

    def _next(self):
        from .bottles import Bottles
        self.switch_view_trigger.emit(Bottles(self.barbot_, self.recipes))

    def _show_details(self, recipe_set: RecipeSet):
        page = self._replace_page()
        title = QtWidgets.QLabel(recipe_set.name)
        title.setProperty("class", "RecipeTitle")
        page.layout().addWidget(title)
        texts = [recipe_set.description]
        if recipe_set.by_hand:
            texts.append(f"Zusätzlich von Hand: {recipe_set.by_hand}")
        # every port as it will be, not only the changed ones: setting up the
        # machine from the shelf needs the whole list
        plan = plan_ports(self.barbot_.ports, recipe_set)
        swaps = port_swaps(self.barbot_.ports, plan)
        if swaps:
            texts.append(f"Belegung ({len(swaps)} Positionen ändern sich):")
        else:
            texts.append("Belegung (alles ist schon angeschlossen):")
        for port, ingredient in sorted(plan.items()):
            name = ingredient.name if ingredient is not None else "leer"
            old = self.barbot_.ports.ingredient_at_port(port)
            if old == ingredient:
                change = ""
            elif old is None:
                change = " (neu)"
            else:
                change = f" (statt {old.name})"
            texts.append(f"Position {port + 1}: {name}{change}")
        for text in texts:
            label = QtWidgets.QLabel(text)
            label.setWordWrap(True)
            page.layout().addWidget(label)

        row = QtWidgets.QWidget()
        row.setLayout(QtWidgets.QHBoxLayout())
        page.layout().addWidget(row)
        switch_button = QtWidgets.QPushButton("Wechseln")
        switch_button.setProperty("class", "PrimaryButton")
        switch_button.clicked.connect(lambda _, s=recipe_set: self._switch(s))
        row.layout().addWidget(switch_button)
        cancel_button = QtWidgets.QPushButton("Abbrechen")
        cancel_button.clicked.connect(self._show_list)
        row.layout().addWidget(cancel_button)
        page.layout().addWidget(QtWidgets.QWidget(), 1)
        page.layout().setAlignment(row, QtCore.Qt.AlignCenter)

    def _switch(self, recipe_set: RecipeSet):
        """Put the set's ingredients on the ports and show its recipes"""
        ports = self.barbot_.ports
        ports.update(plan_ports(ports, recipe_set))
        ports.save()
        self.barbot_.config.recipe_set = recipe_set.identifier
        self.barbot_.config.save()
        self.recipes.set_directory = recipe_set.directory
        self.recipes.load()
        self.show_message_trigger.emit(f"Rezeptset '{recipe_set.name}' ist aktiv.")
        self._show_list()
