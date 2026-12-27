# Play-mode validation

## Asset validation

Using the existing strict CEP diagnostic:

* `SELN0.CEP` through `SELN3.CEP`, member key `1`, each decode exactly to
  640x100 with no packet overrun or trailing bytes;
* `BUTTONS.CEP` keys `basic`, `master`, `adventur`, and `random` each decode to
  144x32;
* keys `new`, `play`, and `quit` each decode to 80x32;
* all decode successfully with `SELSCRN.PAL`, whose proven expanded layout is
  768 six-bit VGA DAC bytes.

These dimensions match the literal draw records in `FUN_10af_0440`.

## DOS runtime comparison

Task 5 initially lacked a local capture, but Task 5.1 supplies direct observations
from the original DOS runtime. Those observations are treated as runtime evidence
below; no new screenshot artifact was supplied for pixel comparison.

Therefore these remain **UNKNOWN pending runtime validation**:

* initial selection on saved/non-reset entry paths (normal/reset Basic is confirmed);
* the physical trigger for reverse selection;
* whether keyboard arrows synthesize selection events;
* hover effects and cursor appearance;
* captured-time palette fade/intensity and decorative animation phase;
* pixel-level comparison of the assembled menu.

No `modeview` executable is included: implementing interaction before those
physical input mappings and the remaining animated overlays are validated would
violate the no-invention requirement.

## Task 5.1 supplied runtime evidence

The original game now confirms a normal/reset initial display of `MODE:BASIC`,
no visual hover change, left-click forward cycling through all four modes,
left-click PLAY activation, and no action from right-click PLAY. These
observations resolve left-button forward cycling and the normal/reset initial
selection; they do not resolve the reverse-cycle event or arrow keys.

PLAY in the observed saved Basic case displayed the scoreboard and then restored
the prior state/location. NEW displayed the combined-name prompt and later the
start-new-game confirmation; `N` did not start a game. Static control flow now
also proves that this No branch reloads the front-menu buttons and continues the
menu loop.
