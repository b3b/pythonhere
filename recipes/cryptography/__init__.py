from os.path import isfile, join

from pythonforandroid.recipes.cryptography import (
    CryptographyRecipe as UpstreamCryptographyRecipe,
)


def _is_armv7(arch, recipe):
    return arch.arch == "armeabi-v7a"


class CryptographyRecipe(UpstreamCryptographyRecipe):
    # Adapted from https://github.com/kivy/python-for-android/pull/3384.
    # Remove when p4a supplies target headers and cc tools for cryptography.
    # PyProjectRecipe already sets INCLUDEPY to the target Python include root.
    patches = [("android-cross-include-dir.patch", _is_armv7)]

    def get_recipe_env(self, arch, **kwargs):
        env = super().get_recipe_env(arch, **kwargs)

        if _is_armv7(arch, self):
            # Maturin needs the API level to tag the Android wheel.
            env["ANDROID_API_LEVEL"] = str(self.ctx.ndk_api)

            # Use p4a's API-specific NDK linker as the cc crate's compiler too.
            target = env["CARGO_BUILD_TARGET"].replace("-", "_")
            env[f"CC_{target}"] = env[f"CARGO_TARGET_{target.upper()}_LINKER"]
            env[f"AR_{target}"] = self.ctx.ndk.llvm_ar

        # Workaround for `ImportError: dlopen failed: cannot locate symbol`
        # https://github.com/kivy/python-for-android/issues/3329
        python_link_version = self.ctx.python_recipe.link_version
        link_arg = f"-Clink-arg=-lpython{python_link_version}"

        rustflags = env.get("RUSTFLAGS", "").split()

        if link_arg not in rustflags:
            rustflags.append(link_arg)

        env["RUSTFLAGS"] = " ".join(rustflags)

        return env

    def install_libraries(self, arch):
        super().install_libraries(arch)
        # PyO3's abi3 build can also need CPython's libpython3.so shim.
        # p4a only packages the versioned libpython by default.
        lib_dir = self.ctx.python_recipe.link_root(arch.arch)
        shim = join(lib_dir, "libpython3.so")
        if isfile(shim):
            self.install_libs(arch, shim)


recipe = CryptographyRecipe()
