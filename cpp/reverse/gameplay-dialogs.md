# Common gameplay dialogs

`FUN_13c9_076e` copies its input, wraps at the last space after the scan count
passes 22 characters, and stores lines in 24-byte slots. It creates a 210-pixel
wide surface of height `15*line_count + 20 + DS:843c`, clears it to palette
index `0xb4`, draws a one-pixel index-`0x20` frame, and draws the active
`NTOPAZ11.FNP` font at `(10,10+15*n)` in index `0x20`. The result is placed at
screen `(220,150)`. Ordinary messages block the gameplay loop: Enter or left
click returns true; Escape, right click, or another input returns false. Outcome
callers ignore that boolean, so either dismisses the message. Gameplay and the
elapsed timer are paused while the synchronous call is active.

Relevant `FUN_12dc_09d4` messages are:

* Basic/Master/Adventure success: `Congratulations!  You've earned %d points.`
* Master positive bonus: `You receive a bonus of %d for beating the average time!`
* Random success also selects `You win!  Congratulations.` or `You win.` plus a generated Random result message.
* DUMP loss preface at 50 pieces: `You've dumped 50 pieces.`
* Basic/Master/Adventure loss: `You lost!  %d points will be deducted from your score!`
* Random loss prefix: `Sorry, you lose.` or `You lose again!`, plus a generated Random result message.
* Adventure follow-up: `You lose one life!` or `You are out of lives!`

Success and loss stop music before their first dialog. The native SHOE host
implements the non-Random earned-points message, optional DUMP preface, exact
loss message, and Adventure life follow-up used by the shared path.

Exit uses `FUN_1723_000c`, not the ordinary result return. It sets `DS:843c=1`,
renders the exact text `Do you want to exit?`, then accepts only `Y/y` or `N/n`.
There are no drawn Yes/No buttons and mouse input is not accepted by this choice
loop. The saved background is restored afterward; Yes returns 1 and No returns
0. Gameplay/timer execution is paused during the prompt, while this path has no
music-stop call. The Windows host now uses this framebuffer prompt instead of
changing its native title.

The contents returned by Random-only generators `FUN_127b_039a/0438/04d6/0574`
remain UNKNOWN and are not approximated. The standalone SHOE bootstrap is Basic,
so those generators are not reachable in the current host.

## Task 23 mode-specific dialogs

The exact common texts are `Congratulations!  You've earned %d points.`, `You
receive a bonus of %d for beating the average time!`, and `You lost!  %d points
will be deducted from your score!`. Adventure appends `You lose one life!` or
`You are out of lives!`; successful threshold crossing later presents
`Congratulations!  You win an extra life.`

Random success uses `You win!  Congratulations.` only on try 1 and `You win.`
only after try 10. Random loss uses `Sorry, you lose.` on try 1 and `You lose
again!` otherwise. The following generated line comes from TUNE.DAT WINA/WINB
or LOSEA/LOSEB, selected by try <=10 versus >10 and the original RNG.

## Task 26 Random pre-launch use

The coordinator's direct Random path calls this exact helper with
`Press enter to play %s`, substituting `DS:0662[selected ordinal]`. Unlike a
normal caller, it ignores the helper return, so Enter, Escape, left click, and
right click all proceed into the selected puzzle. See `play-mode-semantics.md`
for the proven four-case Random lifecycle.
