# pylint: disable=missing-module-docstring, missing-class-docstring, missing-function-docstring, protected-access
import os
import threading
import pytest
from pytestqt.qtbot import QtBot
from PyQt5 import QtWidgets

from barbot.logic import PortConfiguration, BarBotConfig, BarBot, Mainboard
from barbot.logic.recipes import RecipeCollection
from barbot.logic.recipes.recipe import load_recipe_from_file
from barbot.logic.config import get_ingredient_by_identifier
from barbot.logic.communication import BoardType
from barbot.logic.communication import MainboardConnectionMockup, InstantClock
from barbot.gui.main_window import MainWindow
from barbot.gui.view.user import ListRecipes, RecipeNewOrEdit
from barbot.gui.view.user import SingleIngredient, Statistics, OrderRecipe
from barbot.gui.view.admin import AdminLogin, BalanceCalibration, Overview
from barbot.gui.view.admin import Bottles, Cleaning, MachineSettings, Modules, Priming, RemoveRecipe
from barbot.gui.common import set_no_spacing

# shipped recipes, used so the tests don't depend on the user's ~/.config/barbot
standard_recipes_path = os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "recipe-collections", "standard-set"
)


def create_test_ports() -> PortConfiguration:
    """Port configuration with a few ingredients connected, independent of ports.yaml"""
    ports = PortConfiguration(load_on_init=False)
    ports.update({
        0: get_ingredient_by_identifier("rum weiss"),
        1: get_ingredient_by_identifier("vodka"),
        2: get_ingredient_by_identifier("saft orange"),
    })
    return ports


def create_test_recipes() -> RecipeCollection:
    """Recipe collection filled with the shipped standard recipes"""
    collection = RecipeCollection()
    for file in sorted(os.listdir(standard_recipes_path)):
        if file.endswith(".yaml") and file != "set.yaml":
            recipe = load_recipe_from_file(standard_recipes_path, file)
            if recipe is not None:
                collection._recipes.append(recipe)
    return collection


class TestGui:
    @pytest.fixture
    def mainboard_connection_mockup(self) -> MainboardConnectionMockup:
        # simulated time: the fake mainboard answers as if each command took
        # its duration, without waiting (B-014)
        result = MainboardConnectionMockup(clock=InstantClock())
        result.duration_DO = 0.5
        result.duration_SET = 0.1
        result.duration_GET = 0.1
        return result

    @pytest.fixture
    def main_window(self, qtbot: QtBot, mainboard_connection_mockup):
        ports = create_test_ports()
        config = BarBotConfig()
        mainboard = Mainboard(mainboard_connection_mockup)
        bot = BarBot(config, ports, mainboard)
        boards_encoded = 1 << BoardType.BALANCE.value | 1 << BoardType.MIXER.value
        mainboard_connection_mockup.set_result_for_getter(
            "GetConnectedBoards", boards_encoded
        )
        recipe_collection = create_test_recipes()
        bar_bot_thread = threading.Thread(target=bot.run)
        bar_bot_thread.start()
        qtbot.waitUntil(lambda: not bot.is_busy, timeout=10000)
        window = MainWindow(bot, recipe_collection)
        window.show()
        qtbot.addWidget(window)
        yield window
        bot.abort()
        bar_bot_thread.join(2)

    @pytest.mark.timeout(20)
    def test_single_ingredient(self, main_window, mainboard_connection_mockup, qtbot: QtBot):
        mainboard_connection_mockup.clear_command_history()
        view = SingleIngredient(main_window.barbot_, main_window.recipes)
        main_window.set_view(view)
        view._ingredient_widget.setCurrentIndex(2)
        view._amount_widget.setCurrentIndex(3)
        print("Barbot is in state:", main_window.barbot_.state)
        view._start_button.click()
        mainboard_connection_mockup.set_result_for_getter("HasGlas", 1)
        qtbot.waitUntil(
            lambda: "Draft" in mainboard_connection_mockup.command_history
            and not main_window.barbot_.is_busy,
            timeout=15000,
        )

    def test_admin_views(self, main_window: MainWindow, qtbot: QtBot):
        admin_views = [
            AdminLogin,
            BalanceCalibration,
            Overview,
            Bottles,
            Priming,
            Cleaning,
            Modules,
            MachineSettings,
            RemoveRecipe,
        ]
        for view in admin_views:
            view_instance = view(main_window.barbot_, main_window.recipes)
            main_window.set_view(view_instance)
            qtbot.wait(200)

    def test_order_recipe(self, main_window: MainWindow, qtbot: QtBot):
        qtbot.wait(200)
        # take the first recipe from the list
        recipe = main_window.recipes._recipes[0]
        main_window.set_view(OrderRecipe(main_window.barbot_, main_window.recipes, recipe))
        qtbot.wait(200)

    def test_views(self, main_window: MainWindow, qtbot: QtBot):
        views = [
            ListRecipes,
            RecipeNewOrEdit,
            SingleIngredient,
            Statistics,
            RecipeNewOrEdit,
        ]
        for view in views:
            main_window.set_view(view(main_window.barbot_, main_window.recipes))
            qtbot.wait(200)


class TestControls:
    def test_set_no_spacing(self):
        layout = QtWidgets.QVBoxLayout()
        set_no_spacing(layout)
        assert layout.spacing() == 0
        margins = layout.contentsMargins()
        assert margins.left() == 0
        assert margins.top() == 0
        assert margins.right() == 0
        assert margins.bottom() == 0
