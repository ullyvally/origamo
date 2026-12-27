# Gameplay level timer

The common timer state is three words: DS:9b32 hours, DS:76b4 minutes and
DS:8414 seconds. Level entry clears all three. `FUN_1000_007a` updates five
`LEDS.CEP` digit draw records at x=494,525,549,579,603 and y=36, yielding the
single-hour-digit format `H:MM:SS`. Completion converts the three fields with
`(hours * 60 + minutes) * 60 + seconds`.

Runtime observation confirms normal elapsed seconds. The Windows host therefore
uses `std::chrono::steady_clock` independently of the fixed gameplay accumulator
controlled by `--tick-hz`. Elapsed time advances only during active gameplay;
it pauses during Escape confirmation and after completion. Whole seconds are
passed to the indexed renderer, which draws the original LED images rather
than a host font.
