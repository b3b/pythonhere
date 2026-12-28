from pathlib import Path

from pythonforandroid.recipes import hostpython3


class HostPython3Recipe(hostpython3.HostPython3Recipe):
    # Keep upstream's patches and preserve the current environment's own pip
    # when p4a runs venv again for another ABI.
    patches = [
        *(
            str(Path(hostpython3.__file__).with_name(p))
            for p in hostpython3.HostPython3Recipe.patches
        ),
        "ensurepip-keep-local-site-packages.patch",
    ]


recipe = HostPython3Recipe()
