from pythonforandroid.logger import info
from pythonforandroid.recipe import PyProjectRecipe


class LiteRTLMAPIRecipe(PyProjectRecipe):
    """python-for-android recipe for Google's LiteRT-LM Python API."""

    version = "0.16.0"

    # Distribution name is "litert-lm-api", but the installed Python package
    # is imported as "litert_lm".
    site_packages_name = "litert_lm"

    # LiteRT-LM Android wheels are built for Android API 23+.
    min_ndk_api_support = 23

    def should_build(self, arch):
        # p4a calls this before the per-ABI pip wheel installation. This
        # recipe has no source URL or native libraries to install separately.
        if arch.arch == "armeabi-v7a":
            info("Skipping LiteRT-LM on armeabi-v7a (no Android wheel)")
            return False
        return super().should_build(arch)

    @staticmethod
    def get_wheel_platform_tags(arch, ctx):
        """Return the wheel platform tag published by LiteRT-LM for this ABI."""

        # LiteRT-LM currently publishes Android wheels for these two ABIs.
        if arch == "arm64-v8a":
            return ["android_23_arm64_v8a"]

        if arch == "x86_64":
            return ["android_23_x86_64"]

        raise RuntimeError(
            f"litert-lm-api does not provide an Android wheel for {arch}"
        )

    def build_arch(self, arch):
        if not self.install_prebuilt_wheel(arch):
            raise RuntimeError(f"Could not install LiteRT-LM for {arch.arch}")

    def get_pip_install_args(self, arch):
        args = super().get_pip_install_args(arch)
        tags = self.get_wheel_platform_tags(arch.arch, self.ctx)
        return [arg for arg in args if not arg.startswith("--platform=")] + [
            f"--platform={tag}" for tag in tags
        ]


recipe = LiteRTLMAPIRecipe()
