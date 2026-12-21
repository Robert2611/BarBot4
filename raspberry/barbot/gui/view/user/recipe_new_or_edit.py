from PyQt5 import QtWidgets, QtCore
from barbot.logic.recipes import RecipeItem, Recipe, clean_recipe_name
from barbot.logic.config import IngredientType, get_all_top_ups
from barbot.logic import RecipeCollection, BarBot
from ...common import InputMethod
from ...controls.list_selector import SelectorButton
from .base import UserView

def _top_up_items():
    """The choices for the top-up: none or one of the drinks poured by hand (B-050)"""
    return [("-", None)] + [(top_up.name, top_up) for top_up in get_all_top_ups()]


class RecipeNewOrEdit(UserView):
    """View for editing existing recpies and creating new ones"""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection, recipe: Recipe = None):
        super().__init__(barbot, recipes)

        if recipe is None:
            self._init_new_recipe()
        else:
            self._init_recipe(recipe)

        self._content.setLayout(QtWidgets.QVBoxLayout())
        self._fixed_content.setLayout(QtWidgets.QVBoxLayout())

        # a new recipe is the "Neu" page, the navigation shows it; editing is no page of its own
        if not self._is_new_cocktail:
            self._add_title_to_fixed_content("Rezept bearbeiten")
            self._set_current_navigation_item(None)
        if self._original_recipe is not None and self._original_recipe.is_fixed:
            hint = QtWidgets.QLabel("Standardrezept: Änderungen werden als eigenes Rezept gespeichert.")
            hint.setWordWrap(True)
            self._fixed_content.layout().addWidget(hint)

        self._add_name_and_instruction()
        self._add_ingredients(10)
        self._add_top_up()
        self._add_filling_and_save_button()

        self._add_dummy_widget_to_content()

        self._update_view()

    def _init_new_recipe(self):
        self._recipe = Recipe()
        self._original_recipe = None
        self._is_new_cocktail = True

    def _init_recipe(self, recipe):
        self._original_recipe = recipe
        self._recipe = recipe.copy()
        self._is_new_cocktail = False

    def _add_name_and_instruction(self):
        # wrapper for name and instruction
        wrapper = QtWidgets.QWidget()
        wrapper.setLayout(QtWidgets.QFormLayout())
        wrapper.layout().setContentsMargins(0, 0, 0, 0)
        self._content.layout().addWidget(wrapper)

        # name
        self._name_widget = QtWidgets.QLineEdit(self._recipe.name)
        self._name_widget.installEventFilter(self)
        label = QtWidgets.QLabel("Name:")
        wrapper.layout().addRow(label, self._name_widget)

        # pre instruction
        self._pre_instruction_widget = QtWidgets.QLineEdit()
        self._pre_instruction_widget.setText(self._recipe.pre_instruction)
        self._pre_instruction_widget.installEventFilter(self)
        label = QtWidgets.QLabel("Vorher:")
        wrapper.layout().addRow(label, self._pre_instruction_widget)

        # post instruction
        widget  = QtWidgets.QLineEdit()
        widget.setText(self._recipe.post_instruction)
        widget.installEventFilter(self)
        self._post_instruction_widget = widget
        label = QtWidgets.QLabel("Nachher:")
        wrapper.layout().addRow(label, self._post_instruction_widget)

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:  # pylint: disable=invalid-name
        """Open the keyboard when a text field is tapped.
        An event filter, not a replaced mousePressEvent holding self: that would be a
        reference cycle that keeps the screen alive after closing (B-047)."""
        if event.type() == QtCore.QEvent.MouseButtonPress and watched in (
                self._name_widget, self._pre_instruction_widget, self._post_instruction_widget):
            self.open_input_method_trigger.emit(watched, InputMethod.KEYBOARD)
            return True  # like the replaced handler: the field itself doesn't handle the tap
        return super().eventFilter(watched, event)

    def _add_ingredients(self, max_count):
        self._content.layout().addWidget(QtWidgets.QLabel("Zutaten:"))
        ingredients_container = QtWidgets.QWidget()
        ingredients_container.setLayout(QtWidgets.QGridLayout())
        self._content.layout().addWidget(ingredients_container, 1)
        # fill grid
        self._ingredient_widgets = []
        for i in range(max_count):
            # get selected checkbox entry or default
            if not self._is_new_cocktail and i < len(self._recipe.items):
                selected_amount = self._recipe.items[i].amount
                selected_ingredient = self._recipe.items[i].ingredient
            else:
                selected_amount = 0
                selected_ingredient = None
            # add ingredient name
            ingredient_widget = self.combobox_ingredients(selected_ingredient)
            ingredient_widget.currentIndexChanged.connect(self._update_view)
            ingredients_container.layout().addWidget(ingredient_widget, i, 0)
            # add ingredient amount
            amount_widget = self.combobox_amounts(selected_amount)
            amount_widget.currentIndexChanged.connect(self._update_view)
            if(i >= len(self._recipe.items) \
               or self._recipe.items[i].ingredient.type == IngredientType.STIRR):
                amount_widget.setVisible(False)
            ingredients_container.layout().addWidget(amount_widget, i, 1)

            # safe references for later
            self._ingredient_widgets.append([ingredient_widget, amount_widget])

    def _add_top_up(self):
        row = QtWidgets.QWidget()
        row.setLayout(QtWidgets.QFormLayout())
        row.layout().setContentsMargins(0, 0, 0, 0)
        self._content.layout().addWidget(row)
        top_up = self._recipe.top_up
        # a module level function: the selector keeps it, so it must not hold the screen (B-047)
        self._top_up_widget = SelectorButton(top_up.name if top_up else "-", _top_up_items,
                                             initial_data=top_up)
        self._top_up_widget.request_selection_trigger.connect(self.open_input_method_trigger.emit)
        row.layout().addRow(QtWidgets.QLabel("Auffüllen:"), self._top_up_widget)

    def _add_filling_and_save_button(self):
        # row for label and button
        row = QtWidgets.QWidget()
        row.setLayout(QtWidgets.QHBoxLayout())
        self._content.layout().addWidget(row)
        # label
        self._filling_label = QtWidgets.QLabel()
        row.layout().addWidget(self._filling_label)
        # save button
        button = QtWidgets.QPushButton("Speichern")
        button.setProperty("class", "PrimaryButton")
        button.clicked.connect(self._save)
        row.layout().addWidget(button)
        row.layout().setAlignment(button, QtCore.Qt.AlignCenter)

    def _get_cocktail_size(self):
        size = 0
        for ingredient_widget, amount_widget in self._ingredient_widgets:
            ingredient = ingredient_widget.currentData()
            amount = int(amount_widget.currentData())
            # ignore the stirring when accumulating size
            if ingredient is None:
                continue
            if ingredient.type == IngredientType.STIRR:
                continue
            if amount < 0:
                continue
            size = size + amount
        return size

    def _force_redraw(self, element):
        element.style().unpolish(element)
        element.style().polish(element)

    def _update_view(self):
        # cocktail size
        size = self._get_cocktail_size()
        max_size = self.barbot_.config.max_cocktail_size
        label = self._filling_label
        label.setText(f"{size} von {max_size} cl")
        has_error = size > max_size
        label.setProperty("class", "HasError" if has_error else "")
        self._force_redraw(label)
        # visibility
        for ingredient_widget, amount_widget in self._ingredient_widgets:
            ingredient = ingredient_widget.currentData()
            should_be_visible = ingredient is not None and ingredient.type != IngredientType.STIRR
            if amount_widget.isVisible() != should_be_visible:
                amount_widget.setVisible(should_be_visible)

    def _save(self):
        # check data: the name is stored as its file can hold it (B-019)
        self._recipe.name = clean_recipe_name(self._name_widget.text() or "")
        if self._recipe.name == "":
            self.show_message_trigger.emit("Bitte einen Namen eingeben")
            return
        if self.recipes.name_is_taken(self._recipe.name, ignore=self._original_recipe):
            self.show_message_trigger.emit("Ein Cocktail mit diesem Namen existiert bereits")
            return
        size = self._get_cocktail_size()
        if size > self.barbot_.config.max_cocktail_size:
            self.show_message_trigger.emit("Dein Cocktail ist zu groß.")
            return
        if size == 0:
            self.show_message_trigger.emit("Der Cocktail ist leer.")
            return
        self._recipe.pre_instruction = self._pre_instruction_widget.text()
        self._recipe.post_instruction = self._post_instruction_widget.text()
        self._recipe.top_up = self._top_up_widget.currentData()
        # prepare data
        self._recipe.items = []
        for ingredient_widget, amount_widget in self._ingredient_widgets:
            ingredient = ingredient_widget.currentData()
            amount = int(amount_widget.currentData())
            if ingredient is None:
                continue
            if amount == 0 and ingredient.type != IngredientType.STIRR:
                continue

            if ingredient.type == IngredientType.STIRR:
                item = RecipeItem(ingredient, 2000)
            else:
                item = RecipeItem(ingredient, amount)
            self._recipe.items.append(item)
        if not self._is_new_cocktail and self._recipe.equal_to(self._original_recipe):
            self.show_message_trigger.emit("Rezept wurde nicht verändert")
            return
        # save copy or new recipe
        if self._is_new_cocktail:
            saved = self.recipes.add(self._recipe)
        else:
            saved = self.recipes.replace(self._original_recipe, self._recipe)
        if not saved:
            self.show_message_trigger.emit("Rezept konnte nicht gespeichert werden")
            return
        if self._is_new_cocktail:
            self._reload_with_message("Neues Rezept gespeichert")
        else:
            self._reload_with_message("Rezept gespeichert")

    def _reload_with_message(self, message):
        # the message first: once the new screen is set, the window no longer listens to this one
        self.show_message_trigger.emit(message)
        self.switch_view_trigger.emit(RecipeNewOrEdit(self.barbot_, self.recipes, self._recipe))
