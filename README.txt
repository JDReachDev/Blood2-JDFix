BLOOD2-JDFIX - Blood II: The Chosen on Windows 11: unlocked FPS, widescreen, raw mouse, fairer enemy aim
========================================================================================================

For the Steam/GOG version 2.1.

WHAT IT DOES
- Unlocks the FPS without speeding up the game. Normally, above 100 FPS the
  game logic (AI, scripts, cutscenes) runs faster than real time, because the
  game step never drops below 0.01 s. This fix patches Server.dll so the logic
  always advances in real time, while rendering runs free (144, 240,
  unlimited...).
- Downloads dgVoodoo2 2.87.6 from its official release and installs it
  (DirectX 6 translated to DirectX 11): stable fullscreen, precise FPS limit
  and VSync.
- Resolution: Blood II crashes when a level starts if the height is above about
  1000 pixels (black screen, window that won't close). Above that limit the
  game runs at 900 lines (1600x900 on a 1920x1080 monitor) and dgVoodoo draws
  the 3D at the desktop resolution, so the picture stays sharp.
- Fairer enemy aim. In the original game enemies shoot you the instant they
  see you (e.g. when you step out from a corner) and never miss while you
  move. Now they need a short reaction time before the first shot, and their
  aim trails a moving player slightly. Both are set per difficulty in
  Blood2Fix_Aim.ini (game folder): run "Aim Settings.bat", change the values,
  save and close Notepad. 0 = original game. Defaults (seconds):
    Easy Lag 0.15 Reaction 0.50 | Medium Lag 0.10 Reaction 0.40
    Hard Lag 0.05 Reaction 0.25 | Insane 0 / 0 (original)
  Works in both the main campaign and Nightmares.
- Always opens on the primary monitor.
- Widescreen Hor+: the vertical view stays the original 4:3 one and you see
  more at the sides. This covers the normal view, the sniper zoom, the Seeing
  Eye and the letterboxed cutscenes, which keep their proportions.
- Raw mouse (Client.exe): the engine rebuilt mouse speed from DirectInput
  timestamps (~16 ms resolution), so aiming was jagged at high FPS. Now mouse
  counts go straight to every frame. The input buffer also grows from 64 to
  1024 events and is emptied every frame: with 1000 Hz+ mice, fast moves no
  longer lose counts.
  Sensitivity is set like in Shogo-JDFix (scale 0.00125 in autoexec.cfg):
  if you change it from the game menu, running the installer sets it back.
  Mouse movement is spread evenly over the frames (about 12 ms): no more
  "slow-slow-jump" stutter when the mouse rate (e.g. 125 Hz) doesn't match the
  FPS. No counts are lost.

INSTALL
1. Close the game.
2. Double-click Install.bat.
3. Choose the FPS. Your monitor's refresh rate is detected automatically and
   the recommended choice (ENTER) is 3 FPS below it (e.g. 97 on 100 Hz, 141 on
   144 Hz): responsive mouse like in modern games, ideal with G-Sync/FreeSync.
   Other options: V-Sync at the monitor's refresh rate, 144, 240, unlimited or
   a custom value.
An internet connection is needed the first time: dgVoodoo2 is downloaded from
its author's official GitHub page and verified (SHA-256) before use.
The game is found automatically (Steam, registry). If it isn't, you are asked
to pick the folder. Before changing anything, the installer checks that the
files are those of version 2.1 and saves a copy in Blood2Fix_Backup.

Command line (optional):
  Install.bat -Silent           (fully automatic, recommended limit)
  Install.bat -Fps 240 -VSync 0 -Silent
  Install.bat -Fps 0            (unlimited FPS)
  Install.bat -GameDir "D:\Games\Blood II"

UNINSTALL
Double-click Uninstall.bat: the original files come back and dgVoodoo2 is
removed.

NOTES
- Do not force antialiasing or anisotropic filtering in dgVoodooCpl: with
  LithTech they break the menus.
- To change the FPS limit after installing, run Install.bat again, or edit
  FPSLimit in dgVoodoo.conf.
- G-Sync/FreeSync monitors: for the most responsive mouse pick a limit 3 FPS
  below the refresh rate (e.g. 97 on 100 Hz, 141 on 144 Hz). Above the refresh
  rate the driver's V-Sync queues frames and the mouse reaches the screen
  ~40 ms late instead of ~10-15 ms.
- In the launcher, under the display options, pick the renderer
  "dgVoodoo DX API Layer".
