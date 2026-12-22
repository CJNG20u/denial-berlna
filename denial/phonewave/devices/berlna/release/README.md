# Denial for the Motorola edge 2021 (XT2141-2)

Denial Mobile, with fixes for this phone: calls (earpiece and loudspeaker),
VoLTE, SMS, mobile data, GPS, Wi-Fi, Bluetooth, fingerprint, camera,
flashlight, MTP file sharing, notification and ringtone sounds, a quick
shutdown, plus the Play Store, Chromium, Files and mpv. The lock screen has
flashlight and camera shortcuts.

**Installing erases everything on the phone.**

> **⚠ Use at your own risk.** Installing this erases your phone and replaces
> its software. This is a community port provided **as is, without any
> warranty**. The author is **not responsible** for bricked or damaged
> phones, lost data, or any other problem that results from installing or
> using it. If you aren't comfortable with that, don't install it.

This project isn't affiliated with Motorola, Qualcomm or the Denial project.

## What's new in v1.1

- **Google sign-in works:** the Play Store no longer loops on the sign-in
  page, and Google Play services installs. (Android's WebView is now
  switched on automatically.)
- **No beeping during downloads:** notifications chime only when they're
  new, not for each progress update, and at most once every 10 seconds
  per app.

If you installed v1, you can install v1.1 the same way. It erases the
phone again, so back up first.

## Supported phone: check yours first

This release supports **exactly one phone**. It was built and tested on it:

| | Supported |
|---|---|
| Phone | **Motorola edge (2021)**, codename **berlna** |
| Model number | **XT2141-2** |
| Variant | US retail, unlocked (`berlna_global`, channel `retus`) |
| Android version before installing | **Android 13** |
| Build number | **T1RM33.1-110-17-8-2** |
| Bootloader | **unlocked** (Motorola's official unlock) |

**How to check, on the phone (in Android):**

- **Model number:** Settings > About phone > Model. It must say
  **XT2141-2**.
- **Build number:** Settings > About phone > Android version > Build number.
  It must say **T1RM33.1-110-17-8-2**.
- **Bootloader unlocked:** when the phone starts, an "unlocked bootloader"
  warning screen appears. You unlock it on Motorola's official "Unlock your
  bootloader" page before installing.

**Not supported. Don't install on:**

- **XT2141-1** or any other model number (not tested).
- The **Motorola edge 20**, **edge (2022)**, **edge+** or any other edge:
  these are different phones.
- A phone with a **locked bootloader**, including carrier-locked phones whose
  bootloader can't be unlocked.
- Another build number. The installer also accepts
  **T1RMS33.1-110-17-12**, a later official build for this phone, but it is
  **not tested**. If your phone has a different build, don't install.

The installer double-checks the phone before writing anything. It stops if
the phone isn't a berlna, the bootloader is locked, or the build isn't one
of the two above.

## What you need

1. **A computer:** Windows 10 or 11 (tested), or Linux or macOS.
2. **Google's platform-tools:** download them from
   https://developer.android.com/tools/releases/platform-tools and unzip
   them into the release folder, so a `platform-tools` folder sits next to
   `install.bat`.
3. **On Windows, the phone's USB driver:** install Motorola's "Motorola
   Device Manager" (or Google's USB driver).
4. **The 12 release files**, all in **one folder**: `install.bat`,
   `install.ps1`, `install.sh`, `boot.img`, `SHA256SUMS`, `README.md`, and
   `userdata-000.bin` to `userdata-005.bin`.
5. **A good USB cable**, plugged **directly into the computer** (not a hub).
6. The phone **charged above 60 %**.
7. A **backup** of anything you want to keep: photos, contacts, messages.

## Install: 2 runs of the installer, about 15 minutes

**Windows:** double-click `install.bat`.
**Linux / macOS:** open a terminal in the folder and run `./install.sh`.

### Step 1: the boot image

1. Turn the phone **off**.
2. Hold **Volume Down + Power** until Motorola's bootloader screen appears.
3. Plug in the USB cable.
4. Run the installer. It checks the files and the phone. Type **`YES`**.
5. It writes Denial's boot image and restarts the phone.

(Lines about "Fetching super" or "Failed to fetch" may appear. They're
harmless.)

**The phone then starts up normally** (into Android, or into Denial if it
already had it). **That is expected, nothing went wrong.**

### Open install mode

1. Turn the phone **off**.
2. **Press and hold Volume Up, and while holding it press Power.**
3. Let go of Power when the Motorola logo appears, but **keep holding Volume
   Up for about 20 more seconds**.
4. The phone is now in **install mode**. There is no menu: the screen stays
   dark or on the logo. Keep it plugged in.

(Use Volume **Up**. Volume Down opens Motorola's bootloader again.)

### Step 2: the system

1. Run the installer again.
2. It says **"Phone found in Denial's install mode"**. Type **`ERASE`**.
3. It writes the system in 6 parts, about a minute each. **Don't unplug
   the phone.**
4. When it says **Installed**, the phone restarts by itself.

### Step 3: setup

The phone starts Denial's setup: your name, a PIN, fingerprints and Wi-Fi.
After your first login, the lock screen builds its flashlight and camera
shortcuts. This needs Wi-Fi and takes **10 to 15 minutes**, during which the
phone is busy and warm. That happens only once.

## If something goes wrong

Stop and keep the installer's window open. The phone can't be harmed by
running the installer again.

- **"This does not look like a Motorola edge 2021"**, **"The bootloader is
  locked"** or **"This phone's Motorola build is ..."**: your phone isn't
  the supported one, or isn't ready. Nothing was written.
- **A USB error** such as `AdbWriteEndpointSync failed` or "A device
  attached to the system is not functioning": the USB connection dropped.
  Nothing is wrong with the phone. Unplug the cable and plug it into a
  **different port directly on the computer** (a different cable helps
  too). Wait 10 seconds and run the installer again.
- **Step 2 stopped partway:** run the installer again and type `ERASE`. It
  writes everything again from the start. If it can't find the phone, open
  install mode again (see above).
- **No phone found in step 1:** check the cable, check that the phone shows
  Motorola's bootloader screen, and on Windows check the USB driver.
- **The restart was not confirmed:** wait 2 minutes, then hold Power.

## Notes

- **Reinstalling or repairing** a phone that already runs Denial: open
  install mode (see above), then do step 2.
- **No Motorola or Google firmware is in these files.** Each phone uses its
  own firmware, read from its own partitions at every start.
- **Updates:** `sudo berlna-update` keeps the edge 2021 fixes across Denial
  updates.
- **Display:** 200 % scale. **Sounds:** a short notification chime and a
  ringtone, both original sounds made for this release.
