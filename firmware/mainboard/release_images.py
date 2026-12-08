"""Collect the files flash.bat writes to the mainboard (B-038).

A post-build step of the esp32dev env. It copies PlatformIO's flash images
into $BUILD_DIR/release/ under the names they have in firmware.zip, which the
release workflow zips. The files and offsets are the ones PlatformIO itself
uploads, so a USB flash sets up the bootloader (with rollback), the OTA
partition table and otadata, whatever was on the board before.

The build fails when flash.bat writes a different set of files or offsets
than PlatformIO, when the partition table has no two OTA slots, or when a file
would overwrite the nvs partition: the Bluetooth stack keeps the Pi's pairing
there, so wiping it would break the connection after every USB flash.
"""
import csv
import os
import re
import shutil

Import("env")  # noqa: F821 (provided by PlatformIO)

# PlatformIO's file name -> name in firmware.zip (and in flash.bat)
RELEASE_NAMES = {
    "bootloader.bin": "mainboard_bootloader.bin",
    "partitions.bin": "mainboard_partitions.bin",
    "boot_app0.bin": "mainboard_boot_app0.bin",
    "firmware.bin": "mainboard.bin",
}

FLASH_BAT = os.path.join(env.subst("$PROJECT_DIR"), "..", "flash.bat")  # noqa: F821


def flash_bat_offsets():
    """{name in firmware.zip: offset} as flash.bat's write_flash call has them"""
    with open(FLASH_BAT, encoding="utf-8") as f:
        lines = [line for line in f if "write_flash" in line]
    if len(lines) != 1:
        raise ValueError(f"expected one write_flash call in flash.bat, found {len(lines)}")
    pairs = re.findall(r'(0x[0-9a-fA-F]+)\s+"%batch_path%([^"%]+)"', lines[0])
    return {name: int(offset, 16) for offset, name in pairs}


def platformio_images(build_dir):
    """[(offset, path)] of every file PlatformIO's upload writes"""
    images = [(int(env.subst(offset), 16), env.subst(path))  # noqa: F821
              for offset, path in env.get("FLASH_EXTRA_IMAGES", [])]  # noqa: F821
    images.append((int(env.subst("$ESP32_APP_OFFSET"), 16),  # noqa: F821
                   os.path.join(build_dir, "firmware.bin")))
    return images


def partitions():
    """{subtype: (offset, size)} of the partition table PlatformIO builds"""
    result = {}
    with open(env.subst("$PARTITIONS_TABLE_CSV"), encoding="utf-8") as f:  # noqa: F821
        for row in csv.reader(line for line in f if not line.lstrip().startswith("#")):
            if len(row) >= 5:
                result[row[2].strip()] = (int(row[3], 0), int(row[4], 0))
    return result


def check(images, bat_offsets, table):
    errors = []
    built = {}
    for offset, path in images:
        name = RELEASE_NAMES.get(os.path.basename(path))
        if name is None:
            errors.append(f"PlatformIO flashes {path}, which the release doesn't know")
        else:
            built[name] = offset
    if built != bat_offsets:
        errors.append(f"flash.bat writes {fmt(bat_offsets)}, PlatformIO writes {fmt(built)}")
    for subtype in ("ota", "ota_0", "ota_1", "nvs"):
        if subtype not in table:
            errors.append(f"the partition table has no {subtype} partition")
    if "nvs" in table:
        nvs_start, nvs_size = table["nvs"]
        for offset, path in images:
            if offset < nvs_start + nvs_size and nvs_start < offset + os.path.getsize(path):
                errors.append(f"{os.path.basename(path)} at {offset:#x} overlaps nvs, "
                              "which holds the Bluetooth pairing")
    return errors


def fmt(offsets):
    return ", ".join(f"{name} at {offset:#x}" for name, offset in
                     sorted(offsets.items(), key=lambda item: item[1]))


def collect_release_images(source, target, env):
    build_dir = env.subst("$BUILD_DIR")
    images = platformio_images(build_dir)
    errors = check(images, flash_bat_offsets(), partitions())
    if errors:
        for error in errors:
            print(f"release_images.py: {error}")
        return 1
    release_dir = os.path.join(build_dir, "release")
    os.makedirs(release_dir, exist_ok=True)
    for offset, path in images:
        shutil.copyfile(path, os.path.join(release_dir, RELEASE_NAMES[os.path.basename(path)]))
    print(f"release_images.py: flash files in {release_dir}")
    return 0


# rebuilding the image when flash.bat changes runs the check again
env.Depends("$BUILD_DIR/${PROGNAME}.bin", FLASH_BAT)  # noqa: F821
env.AddPostAction("$BUILD_DIR/${PROGNAME}.bin", collect_release_images)  # noqa: F821
