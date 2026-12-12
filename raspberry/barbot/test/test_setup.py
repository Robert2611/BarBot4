from pathlib import Path

from barbot import setup

# the 19 recipes older versions copied into the user's recipes (recipe-collections/standard)
OLD_STANDARD_RECIPES = Path(__file__).parent / "data" / "old-standard-recipes"


def run_setup(config_dir: Path, monkeypatch):
    monkeypatch.setenv(setup.DATA_DIRECTORY_ENV, str(config_dir))
    setup.main()


def files(folder: Path) -> list:
    return sorted(p.name for p in folder.iterdir())


def test_setup_creates_folders_and_copies_no_recipes(tmp_path, monkeypatch):
    run_setup(tmp_path, monkeypatch)

    assert (tmp_path / "log").is_dir()
    assert (tmp_path / "old_recipes").is_dir()
    assert files(tmp_path / "recipes") == []


def test_the_fingerprints_are_those_of_the_old_standard_recipes():
    assert {setup.recipe_fingerprint(p) for p in OLD_STANDARD_RECIPES.glob("*.yaml")} == setup.OLD_STANDARD_RECIPES


def test_unchanged_standard_copies_go_to_old_recipes(tmp_path, monkeypatch):
    data = tmp_path / "data"
    recipes = data / "recipes"
    recipes.mkdir(parents=True)
    for path in OLD_STANDARD_RECIPES.glob("*.yaml"):
        (recipes / path.name).write_bytes(path.read_bytes())
    # the app rewrites a hand-written date, that is no change of the recipe
    anti = recipes / "Anti.yaml"
    anti.write_text(anti.read_text(encoding="utf-8").replace("created: 2019-12-27 19:26:09",
                                                             "created: 2019-12-27 19:26:09.000000"),
                    encoding="utf-8")
    # an edited copy stays
    ina = recipes / "Ina.yaml"
    ina.write_text(ina.read_text(encoding="utf-8").replace("amount: 10.0", "amount: 11.0"), encoding="utf-8")
    (recipes / "Mein Drink.yaml").write_text("mine", encoding="utf-8")

    run_setup(data, monkeypatch)

    assert files(recipes) == ["Ina.yaml", "Mein Drink.yaml"]
    old = files(data / "old_recipes")
    assert len(old) == 18 and "Anti_001.yaml" in old


def test_fixed_recipes_become_user_recipes(tmp_path, monkeypatch):
    (tmp_path / "fixed_recipes").mkdir()
    (tmp_path / "recipes").mkdir()
    (tmp_path / "old_recipes").mkdir()
    (tmp_path / "fixed_recipes" / "Fest.yaml").write_text("fest", encoding="utf-8")
    (tmp_path / "fixed_recipes" / "Doppelt.yaml").write_text("fixed", encoding="utf-8")
    (tmp_path / "recipes" / "Doppelt.yaml").write_text("user", encoding="utf-8")
    (tmp_path / "old_recipes" / "Doppelt_001.yaml").write_text("older", encoding="utf-8")

    run_setup(tmp_path, monkeypatch)

    assert not (tmp_path / "fixed_recipes").exists()
    assert (tmp_path / "recipes" / "Fest.yaml").read_text(encoding="utf-8") == "fest"
    assert (tmp_path / "recipes" / "Doppelt.yaml").read_text(encoding="utf-8") == "user"
    assert (tmp_path / "old_recipes" / "Doppelt_002.yaml").read_text(encoding="utf-8") == "fixed"


def test_setup_uses_the_platform_config_dir_without_override(tmp_path, monkeypatch):
    monkeypatch.delenv(setup.DATA_DIRECTORY_ENV)
    monkeypatch.setattr(setup, "user_config_dir", lambda name: str(tmp_path / name))
    setup.main()
    assert (tmp_path / "barbot" / "recipes").is_dir()
