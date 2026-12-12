import hashlib
import os
import shutil
from pathlib import Path
from platformdirs import user_config_dir

# same override as barbot.logic.config.directories, not imported to keep setup lightweight
DATA_DIRECTORY_ENV = "BARBOT_DATA_DIR"

# Older versions copied recipe-collections/standard into the user's recipes. These
# are the SHA-256 (first 16 hex digits) of those 19 files without their 'created:'
# line, which the app may have rewritten. A copy still matching is unchanged and
# goes to old_recipes: the recipe sets bring the recipes now (B-049).
OLD_STANDARD_RECIPES = {
    "15e72a7c874b4c3e", "9769d52462ef89fd", "ec58095f7708da87", "ac54d7e8dd2cb8c3",
    "c12640a306773eba", "ceee2b42b5de5404", "b02b781166baa7a2", "f7daa66265c4b233",
    "683b291464edd406", "3e6b37814f4a2479", "5ecd9b94a12ee17c", "af6af2bb5f660e80",
    "c39c2a57475b7d8e", "cb2a28ec81d59f79", "47edf7cb7f3fdf8b", "200c94b1242e2a80",
    "6a9daab4abed2003", "3dca9913cbbe47d5", "401263bb2d034df4",
}


def recipe_fingerprint(path: Path) -> str:
    """SHA-256 (first 16 hex digits) of a recipe file without its 'created:' line"""
    lines = path.read_bytes().splitlines(keepends=True)
    content = b"".join(line for line in lines if not line.startswith(b"created:"))
    return hashlib.sha256(content).hexdigest()[:16]


def free_path(folder: Path, name: str) -> Path:
    """A free path in folder for name: <stem>_001.yaml, <stem>_002.yaml, ...
    (the same naming as removed recipes in old_recipes)"""
    stem = Path(name).stem
    index = 1
    while (folder / f"{stem}_{index:03d}.yaml").exists():
        index += 1
    return folder / f"{stem}_{index:03d}.yaml"


def move_fixed_recipes(data_folder: Path):
    """fixed_recipes/ is gone (B-049): its recipes become the user's own. One
    whose name is taken there goes to old_recipes/ instead, so nothing is lost."""
    fixed_folder = data_folder / "fixed_recipes"
    if not fixed_folder.is_dir():
        return
    for item in sorted(fixed_folder.iterdir()):
        target = data_folder / "recipes" / item.name
        if target.exists():
            target = free_path(data_folder / "old_recipes", item.name)
        print(f"Moving {item} to {target}")
        shutil.move(str(item), str(target))
    fixed_folder.rmdir()


def archive_old_standard_copies(data_folder: Path):
    """Move the unchanged copies of the old standard recipes to old_recipes/"""
    for item in sorted((data_folder / "recipes").glob("*.yaml")):
        if recipe_fingerprint(item) in OLD_STANDARD_RECIPES:
            target = free_path(data_folder / "old_recipes", item.name)
            print(f"Moving unchanged standard recipe {item.name} to {target}")
            shutil.move(str(item), str(target))


def main():
    data_folder = Path(os.environ.get(DATA_DIRECTORY_ENV) or user_config_dir("barbot"))
    print(f"Creating data folders in {data_folder}...")
    for name in ("log", "recipes", "old_recipes"):
        (data_folder / name).mkdir(parents=True, exist_ok=True)
    move_fixed_recipes(data_folder)
    archive_old_standard_copies(data_folder)
    print("Setup complete!")

if __name__ == "__main__":
    main()
