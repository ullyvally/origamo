#pragma once
// Win32 implementation of the AI developer window.
//
// A plain technical top-level window: a read-only text panel with the AI's
// live numbers plus buttons for pause/resume, single stepping and speed.  It is
// created per AI preview, survives after the preview ends (with its controls
// disabled) so previews can be compared, and is only ever closed by the user.
#include "ai_dev_window.h"
#include <memory>

std::unique_ptr<AiDevWindow> create_win32_ai_dev_window();
