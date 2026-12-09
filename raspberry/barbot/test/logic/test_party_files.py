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


# --- limits and skipped files (found by mutation testing, B-048) ---------------

NOW = datetime(2030, 6, 1, 20, 0, 0)


@pytest.fixture(name="fixed_now")
def fixture_fixed_now(monkeypatch):
    class FixedNow(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(party, "datetime", FixedNow)


def recipes_of(parties):
    return [[order.recipe for order in p.orders] for p in parties]


def test_an_orders_file_exactly_a_year_old_counts(orders_dir, fixed_now):
    write_orders(orders_dir, NOW - party.STATISTICS_MAX_DISTANCE - timedelta(seconds=1), GOOD_ORDER)
    write_orders(orders_dir, NOW - party.STATISTICS_MAX_DISTANCE, GOOD_ORDER.replace("Mojito", "Gimlet"))
    assert recipes_of(PartyCollection._get_parties()) == [["Gimlet"]]


def test_a_party_lasts_exactly_its_maximum_duration(orders_dir, fixed_now):
    start = NOW - timedelta(days=10)
    write_orders(orders_dir, start, GOOD_ORDER.replace("Mojito", "First"))
    write_orders(orders_dir, start + party.PARTY_MAX_DURATION, GOOD_ORDER.replace("Mojito", "Last"))
    write_orders(orders_dir, start + party.PARTY_MAX_DURATION + timedelta(seconds=1),
                 GOOD_ORDER.replace("Mojito", "Next"))
    assert recipes_of(PartyCollection._get_parties()) == [["First", "Last"], ["Next"]]


@pytest.mark.parametrize("first", ["empty", "unreadable", "wrong_extension", "wrong_prefix", "bad_date", "old"])
def test_a_skipped_orders_file_does_not_end_the_search(orders_dir, fixed_now, first):
    """The files are read in name order; a skipped one must not stop the rest"""
    early = NOW - timedelta(days=2)
    name = early.strftime("orders %Y-%m-%d %H-%M-%S.yaml")
    if first == "empty":
        (orders_dir / name).write_text("", encoding="utf-8")
    elif first == "unreadable":
        (orders_dir / name).write_text("- recipe: [\n", encoding="utf-8")
    elif first == "wrong_extension":
        (orders_dir / name.replace(".yaml", ".txt")).write_text(GOOD_ORDER, encoding="utf-8")
    elif first == "wrong_prefix":
        (orders_dir / ("a" + name)).write_text(GOOD_ORDER, encoding="utf-8")
    elif first == "bad_date":
        (orders_dir / "orders 0000.yaml").write_text(GOOD_ORDER, encoding="utf-8")
    else:
        write_orders(orders_dir, NOW - timedelta(weeks=60), GOOD_ORDER.replace("Mojito", "Old"))
    write_orders(orders_dir, NOW - timedelta(days=1), GOOD_ORDER)
    assert recipes_of(PartyCollection._get_parties()) == [["Mojito"]]


def write_party(folder, start, count):
    for minute in range(count):
        write_orders(folder, start + timedelta(minutes=minute), GOOD_ORDER)


@pytest.mark.parametrize("count, kept", [(party.PARTY_MIN_ORDER_COUNT - 1, False), (party.PARTY_MIN_ORDER_COUNT, True)])
def test_a_party_needs_its_minimum_of_orders(orders_dir, fixed_now, count, kept):
    write_party(orders_dir, NOW - timedelta(days=5), count)
    collection = PartyCollection()
    # an old party never is the current one: a new one starts
    assert [len(p.orders) for p in collection] == ([count, 0] if kept else [0])
    assert collection.current_party.orders == []


@pytest.mark.parametrize("age, current", [
    (party.PARTY_MAX_DURATION, True),
    (party.PARTY_MAX_DURATION + timedelta(seconds=1), False),
])
def test_the_last_party_goes_on_up_to_its_maximum_duration(orders_dir, fixed_now, age, current):
    write_party(orders_dir, NOW - age, party.PARTY_MIN_ORDER_COUNT)
    collection = PartyCollection()
    assert len(collection.current_party.orders) == (party.PARTY_MIN_ORDER_COUNT if current else 0)
    assert len(collection) == (1 if current else 2)


@pytest.mark.parametrize("data", [
    {"recipe": "Mojito", "date": NOW, "items": {}},
    {"recipe": "Mojito", "date": NOW, "items": "gin"},
])
def test_an_order_needs_a_list_of_items(data):
    from barbot.logic.recipes.order import get_order_from_json
    with pytest.raises(ValueError):
        get_order_from_json(data)
