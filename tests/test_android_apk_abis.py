"""Small APK fixtures for the combined Android release check."""

import io
import subprocess
import sys
import tarfile
from pathlib import Path
from zipfile import ZipFile

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check-android-apk-abis.py"
ARM64 = "arm64-v8a"
ARM32 = "armeabi-v7a"
SITE = "_python_bundle/site-packages/"
RUST = SITE + "cryptography/hazmat/bindings/_rust.abi3.so"
LITERT = SITE + "litert_lm/liblitert-lm.so"


def elf(bits, machine):
    return b"\x7fELF" + bytes([bits, 1]) + bytes(12) + machine.to_bytes(2, "little")


def bundle(files):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as archive:
        for name, content in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(content)
            archive.addfile(entry, io.BytesIO(content))
    return data.getvalue()


@pytest.fixture
def apk_files():
    files = {}
    for abi, header, target in (
        (ARM64, elf(2, 183), "aarch64-linux-android"),
        (ARM32, elf(1, 40), "arm-linux-androideabi"),
    ):
        for lib in ("main", "python3", "midi", "crypto", "ssl"):
            files[f"lib/{abi}/lib{lib}.so"] = header
        modules = {
            RUST: header,
            SITE + "icons_here/__init__.pyc": b"code",
            SITE + "icons_here/fonts/material/MaterialIcons-Regular.ttf": b"font",
            SITE
            + "icons_here/fonts/material/MaterialIcons-Regular.codepoints": b"mic e029",
            SITE + "icons_here/fonts/material/LICENSE": b"Apache License",
            f"_python_bundle/modules/x.cpython-314-{target}.so": header,
        }
        if abi == ARM64:
            modules[LITERT] = header
        files[f"lib/{abi}/libpybundle.so"] = modules
    return files


def audit(tmp_path, files):
    apk = tmp_path / "test.apk"
    with ZipFile(apk, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, bundle(data) if isinstance(data, dict) else data)
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(apk)],
        capture_output=True,
        text=True,
        check=False,
    )


def test_valid_combined_apk(tmp_path, apk_files):
    result = audit(tmp_path, apk_files)
    assert result.returncode == 0, result.stdout
    assert "PASS" in result.stdout


def test_reports_all_wrong_architectures(tmp_path, apk_files):
    apk_files[f"lib/{ARM32}/libmidi.so"] = elf(2, 183)
    modules = apk_files[f"lib/{ARM64}/libpybundle.so"]
    modules[RUST] = elf(1, 40)
    modules[SITE + "stale__mypyc.so"] = elf(2, 62)
    result = audit(tmp_path, apk_files)
    assert result.returncode == 1
    assert "libmidi.so: expected 32-bit ARM, found 64-bit AArch64" in result.stdout
    assert "_rust.abi3.so: expected 64-bit AArch64, found 32-bit ARM" in result.stdout
    assert (
        "stale__mypyc.so: expected 64-bit AArch64, found 64-bit x86-64" in result.stdout
    )


def test_missing_and_unexpected_libraries(tmp_path, apk_files):
    del apk_files[f"lib/{ARM64}/libpython3.so"]
    del apk_files[f"lib/{ARM64}/libpybundle.so"][LITERT]
    modules = apk_files[f"lib/{ARM32}/libpybundle.so"]
    modules[LITERT] = elf(1, 40)
    modules[SITE + "extra.so"] = elf(1, 40)
    result = audit(tmp_path, apk_files)
    assert result.returncode == 1
    assert "libpython3.so: missing" in result.stdout
    assert "liblitert-lm.so: missing" in result.stdout
    assert "unexpected LiteRT-LM" in result.stdout
    assert "extra.so: present only in armeabi-v7a" in result.stdout


def test_hidden_or_malformed_libraries(tmp_path, apk_files):
    apk_files["assets/private.tar"] = {"unmarked": elf(1, 40)}
    apk_files[f"lib/{ARM32}/libcrypto.so"] = b"bad"
    nested = io.BytesIO()
    with ZipFile(nested, "w") as archive:
        archive.writestr("hidden.so", elf(2, 62))
    apk_files[f"lib/{ARM64}/libpybundle.so"]["stdlib.zip"] = nested.getvalue()
    result = audit(tmp_path, apk_files)
    assert result.returncode == 1
    assert "unmarked: native file outside ABI" in result.stdout
    assert "truncated ELF header" in result.stdout
    assert "stdlib.zip!hidden.so" in result.stdout


def test_icons_required_in_each_bundle(tmp_path, apk_files):
    icons = SITE + "icons_here/"
    del apk_files[f"lib/{ARM32}/libpybundle.so"][icons + "__init__.pyc"]
    apk_files[f"lib/{ARM64}/libpybundle.so"][icons + "fonts/material/LICENSE"] = b""
    result = audit(tmp_path, apk_files)
    assert result.returncode == 1
    assert "__init__.pyc: missing icon file" in result.stdout
    assert "LICENSE: empty icon file" in result.stdout


def test_wrong_cpython_filename_even_with_correct_header(tmp_path, apk_files):
    modules = apk_files[f"lib/{ARM64}/libpybundle.so"]
    modules[SITE + "extra.cpython-314-arm-linux-androideabi.so"] = elf(2, 183)
    result = audit(tmp_path, apk_files)
    assert result.returncode == 1
    assert "expected CPython extension target aarch64-linux-android" in result.stdout
