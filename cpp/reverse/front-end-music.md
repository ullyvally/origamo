# Original front-end music recovery (Task 25)

## Member mapping

The interactive `SELN` front end uses **`ORIGAM11.XMI`**. This is an
executable call-site result, not an inference from the member name:

* `FUN_10af_1446` is the already recovered interactive `SELN` menu. At
  `10af:1478..1487` it pushes `0`, pushes DS:`02f5`, and calls
  `FUN_1fde_03b6`.
* The relocated executable DS image maps DS:`02f5` to file offset `0x178b5`,
  whose NUL-terminated bytes are `origam11.xmi`.
* `FUN_1fde_03b6(name, flag)` passes the named archive member to the MIDPAK
  sequence creation path, marks DS:`7716` active, and the menu conditionally
  calls `FUN_1fde_0442` to start it. This is the same proven loader/start family
  used by level XMI selection.

`THEME.XMI` is a different presentation track. Coordinator
`FUN_1723_1214` calls `FUN_1fde_03b6(DS:2a26, 1)` at `1723:1256..1262`, before
QQP, title, and “GAME DESIGNED BY”, then calls `FUN_1fde_0382` at `1723:1274`
before entering `FUN_10af_1446`. DS:`2a26` is `theme.xmi`; it therefore cannot
be assigned to the interactive SELN menu merely because of its name.

## Recovered lifecycle

Every entry to `FUN_10af_1446` loads `ORIGAM11.XMI` before composing and
entering the menu loop. Player selection/name creation and NEW/reset handling
occur inside that invocation, so they retain the same active sequence. The
play-mode/difficulty selection also occurs before the common exit cleanup.

All menu return paths converge on the cleanup at `10af:1ba9`; after the screen
fade/resource cleanup it calls `FUN_1fde_0382` at `10af:1caa`. That routine
stops/releases the active sequence and clears DS:`7716`. PLAY then proceeds to
the coordinator without the menu sequence. For non-Random navigation,
`FUN_1723_1214` subsequently loads DS:`2a30` (`origam1.xmi`) at
`1723:1309..131c`, starts it when music is enabled, runs navigation, and stops it
at `1723:134e`. The selected puzzle member is loaded later from the DS:`0760`
level table. Thus the menu stream does not remain simultaneously active with
navigation or puzzle music.

When navigation returns to the parent, the coordinator loops and calls
`FUN_10af_1446` again. Because the prior sequence was stopped/released and the
menu function loads its member on entry, this is a **restart of
`ORIGAM11.XMI`**, not continuation at the old playback position. A repeated
special return `99` also invokes the menu function anew through the coordinator
loop and therefore reloads/restarts the track.

The calls prove a palette/screen fade before menu audio teardown, but no
music-volume ramp or audio fade is present in this recovered path. Claiming an
audio fade would be unsupported. Exact middleware behavior after a naturally
completed non-looping sequence remains **UNKNOWN** and is not needed for the
native lifecycle mapping.
