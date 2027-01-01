"""Audit native libraries in a combined PythonHere APK without extracting it."""

import argparse
import io
import re
import tarfile
import zlib
from zipfile import BadZipFile, ZipFile

EXPECTED = {"arm64-v8a": (2, 183), "armeabi-v7a": (1, 40)}
TARGETS = {"arm64-v8a": "aarch64-linux-android", "armeabi-v7a": "arm-linux-androideabi"}
PYTHON_SUFFIX = re.compile(r"(\.cpython-\d+[a-z]*)-(.+)\.so$")
MACHINES = {40: "ARM", 183: "AArch64", 62: "x86-64", 3: "x86"}
BUNDLE = "libpybundle.so"
SITE = "_python_bundle/site-packages/"
ICONS = SITE + "icons_here/"
ICON_FILES = {
    ICONS + "__init__.pyc",
    ICONS + "fonts/material/MaterialIcons-Regular.ttf",
    ICONS + "fonts/material/MaterialIcons-Regular.codepoints",
    ICONS + "fonts/material/LICENSE",
}
LITERT = SITE + "litert_lm/liblitert-lm.so"
RUST = SITE + "cryptography/hazmat/bindings/_rust.abi3.so"
REQUIRED = {"libmain.so", "libpython3.so", "libmidi.so", "libcrypto.so", "libssl.so"}
HEADER_SIZE = 20
ARCHIVE_ERRORS = (
    ValueError,
    BadZipFile,
    tarfile.TarError,
    EOFError,
    OSError,
    zlib.error,
)


def architecture(header):
    if len(header) < HEADER_SIZE or header[:4] != b"\x7fELF":
        return "missing or truncated ELF header"
    if header[5] != 1:
        return "unsupported ELF byte order"
    return header[4], int.from_bytes(header[18:20], "little")


def describe(arch):
    if isinstance(arch, str):
        return arch
    elf_class, machine = arch
    bits = {1: "32-bit", 2: "64-bit"}.get(elf_class, f"class {elf_class}")
    return f"{bits} {MACHINES.get(machine, f'machine {machine}')}"


def inspect_file(stream, path, abi, errors):
    """Check native files by content as well as by name, including stdlib.zip."""
    header = stream.read(HEADER_SIZE)
    if header.startswith(b"PK\x03\x04") and not path.endswith(".so"):
        with ZipFile(io.BytesIO(header + stream.read())) as archive:
            for entry in archive.infolist():
                with archive.open(entry) as child:
                    inspect_file(child, f"{path}!{entry.filename}", abi, errors)
        return False
    if not (header.startswith(b"\x7fELF") or path.endswith(".so")):
        return False
    actual = architecture(header)
    if abi is None:
        errors.append(f"{path}: native file outside ABI directory ({describe(actual)})")
    elif actual != EXPECTED[abi]:
        errors.append(
            f"{path}: expected {describe(EXPECTED[abi])}, found {describe(actual)}"
        )
    elif (suffix := PYTHON_SUFFIX.search(path)) and suffix[2] != TARGETS[abi]:
        errors.append(f"{path}: expected CPython extension target {TARGETS[abi]}")
    return True


def inspect_tar(stream, path, abi, errors):
    native = set()
    seen = set()
    with tarfile.open(fileobj=stream, mode="r|*") as archive:
        for member in archive:
            if member.isdir():
                continue
            name = member.name.removeprefix("./")
            full_path = f"{path}!{name}"
            if not member.isfile():
                errors.append(f"{full_path}: unexpected non-regular entry")
                continue
            if name in seen:
                errors.append(f"{full_path}: duplicate archive entry")
            seen.add(name)
            if name in ICON_FILES and not member.size:
                errors.append(f"{full_path}: empty icon file")
            with archive.extractfile(member) as child:
                if inspect_file(child, full_path, abi, errors):
                    native.add(name)
    if abi:
        for missing in sorted(ICON_FILES - seen):
            errors.append(f"{path}!{missing}: missing icon file")
    if abi == "armeabi-v7a" and any(
        name.startswith((SITE + "litert_lm/", SITE + "litert_lm_api-")) for name in seen
    ):
        errors.append(f"{path}: unexpected LiteRT-LM package")
    return native


def inspect_apk(apk, errors):
    libraries = {abi: set() for abi in EXPECTED}
    bundles = {abi: set() for abi in EXPECTED}
    seen = set()
    for entry in apk.infolist():
        path = entry.filename
        if entry.is_dir():
            continue
        if path in seen:
            errors.append(f"{path}: duplicate APK entry")
        seen.add(path)
        abi, name = None, None
        if path.startswith("lib/"):
            _, abi, name = path.split("/", 2)
            if abi not in EXPECTED:
                errors.append(f"{path}: unexpected ABI")
                continue
        with apk.open(entry) as stream:
            if path == "assets/private.tar":
                inspect_tar(stream, path, None, errors)
            elif abi and name == BUNDLE:
                bundles[abi] = inspect_tar(stream, path, abi, errors)
            elif inspect_file(stream, path, abi, errors) and abi:
                libraries[abi].add(name)
    return libraries, bundles


def check_apk(path):
    errors = []
    with ZipFile(path) as apk:
        libraries, bundles = inspect_apk(apk, errors)

    inventories = {}
    for abi in EXPECTED:
        libs, modules = libraries[abi], bundles[abi]
        print(f"{abi}: {len(libs)} libraries, {len(modules)} Python bundle binaries")
        for missing in sorted(REQUIRED - libs):
            errors.append(f"lib/{abi}/{missing}: missing required library")
        if not modules:
            errors.append(f"lib/{abi}/{BUNDLE}: missing or empty Python bundle")
        required = {RUST, LITERT} if abi == "arm64-v8a" else {RUST}
        for missing in sorted(required - modules):
            errors.append(f"lib/{abi}/{BUNDLE}!{missing}: missing required extension")

        # CPython suffixes differ across ABIs. Only ARM64 ships LiteRT-LM.
        inventories[abi] = libs | {
            BUNDLE + "!" + PYTHON_SUFFIX.sub(r"\1.so", name)
            for name in modules - {LITERT}
        }
    for abi, other in (("arm64-v8a", "armeabi-v7a"), ("armeabi-v7a", "arm64-v8a")):
        for extra in sorted(inventories[abi] - inventories[other]):
            errors.append(f"{extra}: present only in {abi}, absent from {other}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk")
    args = parser.parse_args()
    try:
        errors = check_apk(args.apk)
    except ARCHIVE_ERRORS as exc:
        print(f"FAIL {args.apk}: cannot read APK or bundle: {exc}")
        return 1
    for problem in errors:
        print(f"ERROR {problem}")
    if errors:
        print(f"FAIL {args.apk}: {len(errors)} issue(s)")
        return 1
    print(f"PASS {args.apk}: native architectures and inventories match")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
