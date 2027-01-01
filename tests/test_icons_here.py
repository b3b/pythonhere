"""Exercise the Android recipe and installed package without network access."""

import hashlib
import runpy
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

RECIPE = Path(__file__).resolve().parents[1] / "recipes/pythonhere_icons"


@pytest.fixture
def recipe(tmp_path, monkeypatch):
    monkeypatch.setitem(
        sys.modules, "pythonforandroid.recipe", SimpleNamespace(Recipe=object)
    )
    shutil.copytree(RECIPE, tmp_path, dirs_exist_ok=True)
    recipe = runpy.run_path(str(tmp_path / "__init__.py"))["recipe"]
    recipe.name = "pythonhere_icons"
    recipe.ctx = SimpleNamespace(
        packages_path=tmp_path / "cache",
        get_site_packages_dir=lambda arch: tmp_path / arch,
    )
    assets = {
        "MaterialIcons-Regular.ttf": b"font",
        "MaterialIcons-Regular.codepoints": b"stop e047\nmic  e029\nmic_off\te02b\n",
        "LICENSE": b"license",
    }
    manifest = (RECIPE / "sources.sha256").read_text()
    for line in manifest.splitlines():
        digest, source = line.split()
        manifest = manifest.replace(
            digest, hashlib.sha256(assets[Path(source).name]).hexdigest()
        )
    (tmp_path / "sources.sha256").write_text(manifest)

    def download(url, target):
        assert f"/{recipe.version}/" in url
        Path(target).write_bytes(assets[Path(url).name])

    recipe.download_file = Mock(side_effect=download)
    return recipe


def test_install_and_cache(recipe, tmp_path):
    for abi in ("arm64-v8a", "armeabi-v7a"):
        recipe.build_arch(abi)
        fonts = tmp_path / abi / "icons_here/fonts/material"
        assert (fonts / "LICENSE").read_bytes() == b"license"
        assert (fonts / "MaterialIcons-Regular.ttf").read_bytes() == b"font"
    assert recipe.download_file.call_count == 3

    subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            """
import sys
sys.path.insert(0, "arm64-v8a")
from icons_here import glyph, names
assert glyph("material:mic") == "\\ue029"
assert names("material") == ["mic", "mic_off", "stop"]
assert "kivy" not in sys.modules
""",
        ],
        cwd=tmp_path,
        check=True,
    )


def test_bad_download(recipe):
    recipe.download_file.side_effect = lambda url, path: Path(path).write_bytes(b"bad")
    with pytest.raises(ValueError, match="checksum mismatch for font/MaterialIcons"):
        recipe.build_arch("arm64-v8a")


def test_icons(recipe, tmp_path, monkeypatch):
    recipe.build_arch("arm64-v8a")
    site = tmp_path / "arm64-v8a"
    module = runpy.run_path(str(site / "icons_here/__init__.py"))
    register = Mock()
    monkeypatch.setitem(
        sys.modules,
        "kivy.core.text",
        SimpleNamespace(LabelBase=SimpleNamespace(register=register)),
    )
    icon = module["icon"]
    for identifier in ("mic", ":mic", "material:", "material:mic:extra"):
        with pytest.raises(ValueError, match="collection:name"):
            icon(identifier)
    with pytest.raises(KeyError, match="other"):
        icon("other:mic")
    with pytest.raises(KeyError, match="material:unknown"):
        icon("material:unknown")
    register.assert_not_called()
    assert icon("material:mic") == "[font=MaterialIcons]\ue029[/font]"
    assert module["font"]("material") == "MaterialIcons"
    register.assert_called_once_with(
        name="MaterialIcons",
        fn_regular=str(site / "icons_here/fonts/material/MaterialIcons-Regular.ttf"),
    )
