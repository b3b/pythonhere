Android builds
==============

Run ``buildozer android debug`` from the repository root to build one APK for
``arm64-v8a`` and ``armeabi-v7a``. Both require Android 7.0 (API 24) or newer.
LiteRT-LM is available on ARM64 and optional x86_64 builds. ARMv7 omits it.

To test a single architecture, run one of these commands::

    APP_ANDROID_ARCHS=armeabi-v7a buildozer android debug
    APP_ANDROID_ARCHS=x86_64 buildozer android debug

Offline icons
-------------

The ``pythonhere_icons`` recipe downloads and caches Google's classic
Material Icons font, codepoints and Apache 2.0 license. Update the pinned
upstream revision and ``sources.sha256`` together.

The APK check verifies that both ARM bundles contain the Python module
and all three assets.

See ``examples/icons.md`` for usage and the interactive icon browser.

APK verification
----------------

Check the combined APK with Python 3.10 or newer::

    python3 scripts/check-android-apk-abis.py bin/*-arm64-v8a_armeabi-v7a-debug.apk

The debug and release workflows run this check before publishing artifacts.
It checks ELF headers, CPython extension filenames and required libraries,
then compares the two native file lists, allowing for ARM64-only LiteRT-LM.
If the check reports stale libraries, rebuild in a fresh project build
directory and rerun the check. Test startup and native imports on both
architectures before release.
