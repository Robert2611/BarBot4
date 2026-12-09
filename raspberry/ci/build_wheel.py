"""Build the barbot wheel with the mainboard firmware inside (B-040)

Used by the release workflow and by CI. Copies the firmware image to
barbot/firmware/mainboard_ota.bin, writes mainboard_ota.json next to it,
builds the wheel and checks that the wheel holds both files and the recipe
collections. The two firmware files are removed from the checkout again.

    python ci/build_wheel.py --firmware ../firmware/mainboard/.pio/build/esp32dev/firmware.bin \\
        --firmware-version v4.8.0 --commit "$GITHUB_SHA" --out dist [--expect-version 4.8.0]

Run it from raspberry/. The version comes from git (setuptools-scm) and is
printed; --expect-version fails the build when it differs, e.g. a release
whose tag isn't the version setuptools-scm finds.
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

RASPBERRY_DIR = Path(__file__).resolve().parent.parent
FIRMWARE_DIR = RASPBERRY_DIR / "barbot" / "firmware"
FIRMWARE_FILE = FIRMWARE_DIR / "mainboard_ota.bin"
INFO_FILE = FIRMWARE_DIR / "mainboard_ota.json"


def build_wheel(firmware: Path, firmware_version: str, commit: str, out: Path) -> Path:
    """Build the wheel into out and return its path"""
    for path in (FIRMWARE_FILE, INFO_FILE):
        if path.exists():
            raise SystemExit(f"{path} exists already; move it away, it would end up in the wheel")
    out.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copyfile(firmware, FIRMWARE_FILE)
        INFO_FILE.write_text(
            json.dumps({"firmware_version": firmware_version, "commit": commit}, indent=2) + "\n",
            encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, "-m", "pip", "wheel", "--no-deps", "-w", tmp, str(RASPBERRY_DIR)],
                           check=True)
            wheels = list(Path(tmp).glob("barbot-*.whl"))
            if len(wheels) != 1:
                raise SystemExit(f"expected one barbot wheel, got {wheels}")
            wheel = out / wheels[0].name
            shutil.move(wheels[0], wheel)
    finally:
        FIRMWARE_FILE.unlink(missing_ok=True)
        INFO_FILE.unlink(missing_ok=True)
    return wheel


# what the wheel may put into site-packages, besides its .dist-info (B-045)
TOP_LEVEL = {"barbot", "recipe-collections"}


def check_wheel(wheel: Path, firmware: Path, firmware_version: str, commit: str):
    """Fail unless the wheel holds the firmware, its info and the recipe collections,
    and nothing else at the top level than barbot and the recipe collections"""
    with zipfile.ZipFile(wheel) as z:
        names = set(z.namelist())
        top_level = {name.split("/")[0] for name in names}
        extra = sorted(top for top in top_level - TOP_LEVEL if not top.endswith(".dist-info"))
        if extra:
            raise SystemExit(f"{wheel.name} installs more than {sorted(TOP_LEVEL)}: {', '.join(extra)}")
        missing = [name for name in ("barbot/firmware/__init__.py", "barbot/firmware/mainboard_ota.bin",
                                     "barbot/firmware/mainboard_ota.json")
                   if name not in names]
        if not any(name.startswith("recipe-collections/standard/") for name in names):
            missing.append("recipe-collections/standard/")
        if missing:
            raise SystemExit(f"{wheel.name} lacks {', '.join(missing)}")
        if z.read("barbot/firmware/mainboard_ota.bin") != firmware.read_bytes():
            raise SystemExit(f"{wheel.name} holds another firmware than {firmware}")
        info = json.loads(z.read("barbot/firmware/mainboard_ota.json"))
        if info != {"firmware_version": firmware_version, "commit": commit}:
            raise SystemExit(f"{wheel.name} has the wrong firmware info: {info}")


def wheel_version(wheel: Path) -> str:
    """The version in a wheel's file name (barbot-<version>-py3-none-any.whl)"""
    return wheel.name.split("-")[1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--firmware", type=Path, required=True, help="the mainboard's firmware.bin")
    parser.add_argument("--firmware-version", required=True, help="what the firmware reports, e.g. v4.8.0")
    parser.add_argument("--commit", required=True, help="the commit the firmware was built from")
    parser.add_argument("--out", type=Path, required=True, help="folder for the wheel")
    parser.add_argument("--expect-version", help="fail unless the wheel has this version")
    args = parser.parse_args(argv)

    wheel = build_wheel(args.firmware, args.firmware_version, args.commit, args.out)
    check_wheel(wheel, args.firmware, args.firmware_version, args.commit)
    version = wheel_version(wheel)
    if args.expect_version and version != args.expect_version:
        raise SystemExit(f"the wheel has version {version}, expected {args.expect_version}")
    print(f"built {wheel} (barbot {version}, firmware {args.firmware_version})")
    return wheel


if __name__ == "__main__":
    main()
