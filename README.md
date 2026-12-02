# Blood2-JDFpsFix

[![Support me on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/JDReach)

**Blood II: The Chosen (1998) on Windows 11, playing like a modern game.**
Unlocked FPS with the game logic still running in real time, raw mouse input with no lag, correct Hor+ widescreen, and no crash at high resolutions. One double-click installs it on the Steam/GOG version.

---

## What it fixes

| Problem in the original game | What the fix does |
|---|---|
| Above ~100 FPS the whole game (AI, scripts, cutscenes) runs **faster than real time**: the game step never drops below 0.01 s | `Server.dll` patch: the game logic always advances in real time, whatever the frame rate |
| Crashes and broken fullscreen on modern Windows | installs **dgVoodoo2** (DirectX 6 → DirectX 11), downloaded from its author's official page |
| Crash with a black screen when a level starts if the height is above ~1000 pixels | the game runs at 900 lines (1600x900 on 1920x1080) and dgVoodoo draws the 3D at desktop resolution, so the image stays sharp |
| Mouse aim is jagged at high FPS: the engine rebuilt mouse speed from DirectInput timestamps (~16 ms resolution) | `Client.exe` patch: **raw mouse counts** go straight to every frame |
| Fast flicks turn less than slow moves with 1000 Hz+ mice (input buffer overflow) | input buffer 64 → 1024 events, emptied every frame |
| "Slow-slow-jump" camera when the mouse rate (e.g. 125 Hz) and FPS don't line up | movement spread evenly over the frames (~12 ms), no counts lost |
| Widescreen is cropped and stretched (Vert-) | **Hor+** for the normal view, sniper zoom, Seeing Eye and letterboxed cutscenes |
| Opens on the wrong monitor | always opens on the primary monitor |
| ~40 ms input lag when FPS exceed the refresh rate (the driver queues frames) | installer detects your monitor and suggests a cap 3 FPS below its refresh rate (e.g. 97 on 100 Hz) |

## Install

1. Install Blood II from Steam or GOG (version 2.1) and close it.
2. Download this repository: **Code → Download ZIP** (or the zip in *Releases*) and extract it anywhere.
3. Double-click **`Installa.bat`** and press Enter to accept the recommended FPS cap.
4. In the game launcher, under the display options, pick the renderer **"dgVoodoo DX API Layer"**.

The installer finds the game on its own (Steam libraries, registry), checks that every byte it changes is the original one (a different version is refused, nothing is modified), backs up the original files in `Blood2Fix_Backup`, downloads dgVoodoo2 2.87.6 from [the official GitHub release](https://github.com/dege-diosg/dgVoodoo2/releases) and verifies its SHA-256, then applies the patches and sets resolution, FPS cap and mouse.
An internet connection is needed the first time (for dgVoodoo2). If the game folder is in `Program Files`, run `Installa.bat` as administrator.

Command line (optional):
```
Installa.bat -Silent                      fully automatic, recommended cap
Installa.bat -Fps 240 -VSync 0 -Silent
Installa.bat -Fps 0                       no FPS limit
Installa.bat -GameDir "D:\Games\Blood II"
```

## Uninstall

Double-click **`Disinstalla.bat`**: the original files come back and dgVoodoo2 is removed.

## Notes

- **G-Sync / FreeSync monitor:** keep the cap a few FPS below the refresh rate (the default). Above it the driver's V-Sync queues frames and the mouse reaches the screen ~40 ms late instead of ~10-15 ms.
- Don't force antialiasing or anisotropic filtering in `dgVoodooCpl.exe`: with LithTech they break the menus.
- Mouse sensitivity is set to `scale 0.00125` in `autoexec.cfg`, which with raw counts feels like a modern game. Re-running the installer sets it again.
- To change the FPS cap later, run `Installa.bat` again or edit `FPSLimit` in `dgVoodoo.conf`.

## How it works / rebuilding the patches

`files/patches.json` lists every change: file, offset, original bytes, new bytes. `tools/build_blood2.py` generates it from the original game files and documents each patch (needs Python 3, `pefile`, `keystone-engine`):
```
pip install pefile keystone-engine
python tools/build_blood2.py "C:\path\to\original\Blood II"
```

## Support

If this fix brought the game back for you, you can buy me a coffee on [Ko-fi](https://ko-fi.com/JDReach).

## Credits

- **JDReach**: this fix. Sister project: [Shogo-JDFpsFix](https://github.com/JDReachDev/Shogo-JDFpsFix).
- [dgVoodoo2](http://dege.freeweb.hu/) by Dege: not included, downloaded from its official release.
- Blood II: The Chosen © Monolith Productions. This is an unofficial fan patch, not affiliated with the rights holders. It contains no game files: you need your own copy of the game.

