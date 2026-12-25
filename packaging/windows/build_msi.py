"""Wrap AudioToText.exe in a per-user Windows Installer package."""

from __future__ import annotations

import msilib
import msilib.schema
import msilib.sequence
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXE = ROOT / "release" / "windows" / "AudioToText.exe"
ICON = Path(__file__).resolve().parent / "AudioToText.ico"
OUT = ROOT / "release" / "windows" / "AudioToText.msi"
VERSION = "1.2.1"
# Stable across builds so a newer MSI replaces this install.
UPGRADE_CODE = "{7C3E9A14-6B2F-4E5A-9D11-8F4A2B6C0E31}"


def _dialog(db, name: str, title: str, body: str) -> None:
    dialog = msilib.Dialog(db, name, 50, 50, 370, 180, 3, title, "Close", "Close", "Close")
    dialog.text("Body", 20, 30, 330, 80, 196611, body)
    button = dialog.pushbutton("Close", 250, 140, 90, 22, 3, "Close", None)
    button.event("EndDialog", "Return", "1", 1)


def build() -> Path:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else EXE
    if not source.is_file():
        raise SystemExit(f"Missing {source}. Build the exe first.")
    if source.name != "AudioToText.exe":
        raise ValueError("Build from AudioToText.exe before renaming the release asset")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        OUT.unlink()

    product_code = "{" + str(uuid.uuid4()).upper() + "}"
    database = msilib.init_database(
        str(OUT),
        msilib.schema,
        "AudioToText",
        product_code,
        VERSION,
        "AudioToText",
    )
    # Uninstall the old unversioned executable before copying the new one.
    msilib.add_tables(database, msilib.sequence)
    database.OpenView("UPDATE `InstallExecuteSequence` SET `Sequence`=1501 WHERE `Action`='RemoveExistingProducts'").Execute(None)
    msilib.add_data(
        database,
        "Property",
        [
            ("UpgradeCode", UPGRADE_CODE),
            ("ALLUSERS", "2"),
            ("MSIINSTALLPERUSER", "1"),
            ("ARPPRODUCTICON", "AppIcon"),
            ("ARPCOMMENTS", "Local speech to text"),
        ],
    )
    msilib.add_data(
        database,
        "Upgrade",
        [(UPGRADE_CODE, "0.0.0", VERSION, None, 256, None, "PREVIOUSVERSIONS")],
    )
    if ICON.is_file():
        msilib.add_data(database, "Icon", [("AppIcon", msilib.Binary(str(ICON)))])

    cabinet = msilib.CAB("AudioToText")
    # The file is added from the release directory, while the installer
    # destination is a subfolder of the per-user local app data programs folder.
    root = msilib.Directory(database, cabinet, None, str(source.parent), "TARGETDIR", "SourceDir")
    programs = msilib.Directory(database, cabinet, root, "", "ProgramFiles64Folder", ".")
    install = msilib.Directory(database, cabinet, programs, "", "INSTALLDIR", "AUDIOT~1|AudioToText")
    menus = msilib.Directory(database, cabinet, root, "", "ProgramMenuFolder", ".")
    desktop = msilib.Directory(database, cabinet, root, "", "DesktopFolder", ".")

    feature = msilib.Feature(
        database,
        "Complete",
        "AudioToText",
        "Local speech to text",
        1,
        directory="INSTALLDIR",
    )
    feature.set_current()
    install.start_component("AppExe", feature, 0, keyfile="AudioToText.exe")
    install.add_file("AudioToText.exe")

    shortcut_name = "AUDIOT~1|AudioToText"
    msilib.add_data(
        database,
        "Shortcut",
        [
            (
                "StartMenu",
                menus.logical,
                shortcut_name,
                "AppExe",
                "[INSTALLDIR]AudioToText.exe",
                None,
                "Local speech to text",
                None,
                "AppIcon" if ICON.is_file() else None,
                0,
                1,
                "INSTALLDIR",
            ),
            (
                "Desktop",
                desktop.logical,
                shortcut_name,
                "AppExe",
                "[INSTALLDIR]AudioToText.exe",
                None,
                "Local speech to text",
                None,
                "AppIcon" if ICON.is_file() else None,
                0,
                1,
                "INSTALLDIR",
            ),
        ],
    )

    _dialog(database, "ExitDialog", "AudioToText", "AudioToText is installed. Speech models download inside the app.")
    _dialog(database, "FatalError", "AudioToText", "AudioToText could not be installed.")
    _dialog(database, "UserExit", "AudioToText", "Installation was cancelled.")

    cabinet.commit(database)
    database.Commit()
    print(OUT)
    return OUT


if __name__ == "__main__":
    try:
        build()
    except Exception as exc:
        print(exc, file=sys.stderr)
        raise
