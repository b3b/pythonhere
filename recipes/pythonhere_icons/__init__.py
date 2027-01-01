"""Bundle Google's classic Material Icons for offline use."""

import hashlib
import shutil
from pathlib import Path

from pythonforandroid.recipe import Recipe

ROOT = Path(__file__).resolve().parent


class PythonHereIconsRecipe(Recipe):
    version = "10ecc14790612ca8fd164e3f4ffe9c16fc50d5b7"
    depends = ["python3"]

    def build_arch(self, arch):
        package = Path(self.ctx.get_site_packages_dir(arch)) / "icons_here"
        fonts = package / "fonts" / "material"
        fonts.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "icons_here" / "__init__.py", package / "__init__.py")

        # Share verified downloads across ABI builds.
        cache = Path(self.ctx.packages_path) / self.name / self.version
        cache.mkdir(parents=True, exist_ok=True)
        base = f"https://raw.githubusercontent.com/google/material-design-icons/{self.version}"
        for line in (ROOT / "sources.sha256").read_text().splitlines():
            digest, source = line.split()
            path = cache / Path(source).name
            data = path.read_bytes() if path.exists() else b""
            if hashlib.sha256(data).hexdigest() != digest:
                self.download_file(f"{base}/{source}", str(path))
                data = path.read_bytes()
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError(f"Material Icons checksum mismatch for {source}")
            (fonts / path.name).write_bytes(data)


recipe = PythonHereIconsRecipe()
