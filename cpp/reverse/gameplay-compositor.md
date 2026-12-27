# Common gameplay compositor

The level-entry path first establishes the four BORDER bands and three selected
level bands. Static ITM draw records are registered next. Accepted-piece draw
records and active moving pool records are then serviced by the common draw
manager.

A prior port error drew `FUDGE.CEP:fudge` before moving objects. The executable
order in `FUN_1000_05f8` is the reverse: it processes every active moving record
first, then writes the FUDGE draw record at `(626,323)`. The Windows compositor
now follows that order, allowing the original right conveyor edge to occlude a
piece entering from x=650 rather than letting the piece paint over the frame.
This is an ordering correction, not an invented clipping rectangle.

No executable-specific conveyor clipping rectangle has been found. DOS draw
registration supplies image-origin-adjusted coordinates and the renderer clips
only at framebuffer/page boundaries. Accordingly the port does not introduce a
visual-fit clip. The right information surface remains the separately generated
142x124 bitmap-font surface at `(486,100)` described in gameplay-interface.md;
that surface is still unresolved rather than replaced with synthetic UI.

## 1:1 validation presentation

Task 10.3 fixes the native client to exactly 640x400 and removes viewport scale,
letterbox offsets, and inverse scaling from mouse input. `SetProcessDPIAware`
is called before window creation; `AdjustWindowRectEx` sizes a non-resizable
captioned window around a 640x400 client; `GetClientRect` is checked and startup
fails if Windows does not provide that exact client. Client mouse x/y are passed
through unchanged after a 0..639/0..399 bounds check.
