"""Order files of parties: round trips and broken files (B-019)."""
import logging
from datetime import datetime, timedelta

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from barbot.logic.config import get_ingredient_by_identifier
from barbot.logic.config.ingredients import get_all_ingredients
from barbot.logic.recipes import party
from barbot.logic.recipes.party import Party, PartyCollection
from barbot.logic.recipes.recipe import Recipe, RecipeItem

TEXT = st.text(st.characters(blacklist_categories=("Cs",)), min_size=1, max_size=30)
ITEM = st.builds(RecipeItem, st.sampled_from(get_all_ingredients()),
                 st.integers(1, 30) | st.floats(0.5, 30, allow_nan=False))


def make_recipe(name, items):
    recipe = Recipe()
    recipe.name = name
    recipe.items = items
    return recipe


@pytest.fixture(name="orders_dir")
def fixture_orders_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(party, "orders_directory", str(tmp_path))
    return tmp_path


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture], max_examples=30)
@given(st.lists(st.tuples(TEXT, st.lists(ITEM, min_size=1, max_size=5)), min_size=1, max_size=4))
def test_orders_round_trip(orders_dir, orders):
    for file in orders_dir.iterdir():
        file.unlink()
    current = Party()
    for name, items in orders:
        current.add_order(make_recipe(name, items))
    parties = PartyCollection._get_parties()
    assert len(parties) == 1
    loaded = parties[0].orders
    assert [order.recipe for order in loaded] == [name for name, _ in orders]
    for order, (_, items) in zip(loaded, orders):
        assert [(i.amount, i.ingredient) for i in order.items] == \
            [(i.amount, i.ingredient.identifier) for i in items]


def write_orders(folder, when: datetime, text: str):
    name = when.strftime("orders %Y-%m-%d %H-%M-%S.yaml")
    (folder / name).write_text(text, encoding="utf-8")


GOOD_ORDER = "- recipe: Mojito\n  date: 2026-11-30 20:00:00\n  items:\n  - amount: 4\n    ingredient: gin\n"
BROKEN_ORDERS = {
    "broken_yaml": "- recipe: [\n",
    "not_a_list": "recipe: Mojito\n",
    "entry_not_a_mapping": "- Mojito\n",
    "entry_without_items": "- recipe: Mojito\n  date: 2026-11-30 20:00:00\n",
    "item_without_amount": "- recipe: Mojito\n  date: 2026-11-30 20:00:00\n  items:\n  - ingredient: gin\n",
    "not_utf8": None,
}


@pytest.mark.parametrize("case", sorted(BROKEN_ORDERS))
def test_broken_order_file_is_skipped_with_warning(orders_dir, caplog, case):
    now = datetime.now().replace(microsecond=0)
    write_orders(orders_dir, now - timedelta(minutes=2), GOOD_ORDER)
    broken = now - timedelta(minutes=1)
    if BROKEN_ORDERS[case] is None:
        (orders_dir / broken.strftime("orders %Y-%m-%d %H-%M-%S.yaml")).write_bytes(b"\xff\xfe\x00")
    else:
        write_orders(orders_dir, broken, BROKEN_ORDERS[case])
    with caplog.at_level(logging.WARNING):
        parties = PartyCollection._get_parties()
    assert caplog.records
    assert [o.recipe for p in parties for o in p.orders] == ["Mojito"]


def test_order_file_with_a_strange_name_is_skipped(orders_dir, caplog):
    (orders_dir / "orders gestern.yaml").write_text(GOOD_ORDER, encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        assert PartyCollection._get_parties() == []
    assert caplog.records


def test_statistics_skip_unknown_ingredients(orders_dir, caplog):
    write_orders(orders_dir, datetime.now().replace(microsecond=0), GOOD_ORDER.replace(
        "  - amount: 4\n    ingredient: gin\n",
        "  - amount: 4\n    ingredient: gin\n  - amount: 2\n    ingredient: whisky\n"))
    current = PartyCollection._get_parties()[0]
    with caplog.at_level(logging.WARNING):
        statistics = current.get_statistics()
    assert statistics.ingredients_amount == {get_ingredient_by_identifier("gin").name: 4}
    assert caplog.records


def test_party_collection_starts_with_broken_files(orders_dir):
    for minutes in range(1, 7):
        write_orders(orders_dir, datetime.now() - timedelta(minutes=minutes), GOOD_ORDER)
    write_orders(orders_dir, datetime.now(), "- recipe: [\n")
    collection = PartyCollection()
    assert len(collection.current_party.orders) == 6


def test_new_party_starts_now(monkeypatch):
    # the default start must be taken when the party is created, not at import
    later = datetime(2030, 1, 1, 12, 0, 0)

    class FakeDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return later

    monkeypatch.setattr(party, "datetime", FakeDatetime)
    assert Party().start == later


def test_statistics_add_up_orders_by_recipe_hour_and_ingredient():
    from barbot.logic.recipes.order import Order, OrderItem
    gin = get_ingredient_by_identifier("gin")
    start = datetime(2026, 5, 1, 20, 10)
    stir = OrderItem(10, "ruehren")
    the_party = Party(start=start)
    the_party.orders = [
        Order("Gin Tonic", datetime(2026, 5, 1, 20, 15), [OrderItem(4, "gin"), stir]),
        Order("Gin Tonic", datetime(2026, 5, 1, 20, 50), [OrderItem(4, "gin")]),
        Order("Gin Pur", datetime(2026, 5, 1, 21, 5), [OrderItem(2, "gin")]),
        Order("Gin Pur", datetime(2026, 5, 2, 20, 5), [OrderItem(1, "gin")]),
    ]
    statistics = the_party.get_statistics()
    assert statistics.total_cocktails == 4
    assert statistics.cocktail_count == {"Gin Tonic": 2, "Gin Pur": 2}
    assert statistics.ingredients_amount == {gin.name: 11}
    assert statistics.cocktails_by_time == {
        datetime(2026, 5, 1, 20): 2, datetime(2026, 5, 1, 21): 1, datetime(2026, 5, 2, 20): 1}
