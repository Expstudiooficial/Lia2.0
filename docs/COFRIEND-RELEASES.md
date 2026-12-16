# Cofriend downloads and release packaging

Cofriend is the Windows and Android app that uses the LIA engine. The public `lia-v…` releases here contain the engine source and an installable Python wheel. A Python wheel does not install Cofriend.

To distribute the app publicly, create a separate GitHub release for each platform and attach the corresponding tested binary. Use an app-specific tag such as `cofriend-v1.1.0-windows` or `cofriend-v1.1.0-android`. Include the app version, platform, installation steps and signing status in the release notes.

| Platform | File to attach | Installation |
| --- | --- | --- |
| Windows | `cofriend-1.1.0-windows.zip` | Extract all files, then run the Cofriend executable. |
| Android | `cofriend-1.1.0-android.apk` | Open the APK and follow Android’s direct installation prompts. |

Use the ZIP and APK from the native app build. Keep the public LIA source tag and app releases separate. GitHub’s automatically generated source archives for a release in this repository contain this public engine tree. The app builds live in their own build repository.


Cofriend 1.1.1 is the latest available built app version. Its public release assets are copied from the original build and verified against the source release SHA-256 digests. The later LIA starter includes additional contextual follow-up fixes. Android emulator launch verification remains incomplete.
