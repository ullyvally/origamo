# Standalone Origamo level editor (SDL2, Windows/Linux).
# Kept separate from the game build on purpose; it reuses the shared asset code.

CXX ?= g++
CXXFLAGS ?= -std=c++11 -O2 -Wall -Wextra -pedantic

GAME := ../game
INC := -I$(GAME) -I../tools/cepview

SDL_CFLAGS := -DSDL_MAIN_HANDLED $(filter-out -Dmain=SDL_main,$(shell pkg-config --cflags sdl2))
IMAGE_CFLAGS := $(shell pkg-config --cflags libjpeg libpng)
IMAGE_LIBS := $(shell pkg-config --libs libjpeg libpng)

ifeq ($(OS),Windows_NT)
EXE := .exe
SDL_LIBS := -lmingw32 -lSDL2 -mconsole
else
UNAME_S := $(shell uname -s)
ifneq (,$(findstring MINGW,$(UNAME_S)))
EXE := .exe
SDL_LIBS := -lmingw32 -lSDL2 -mconsole
else
EXE :=
SDL_LIBS := $(shell pkg-config --libs sdl2)
endif
endif

EDITOR_SOURCES := \
	level_editor.cpp \
	editor_ui.cpp \
	editor_assets.cpp \
	editor_level.cpp

GAME_SOURCES := \
	$(GAME)/resources.cpp \
	$(GAME)/level_definition.cpp \
	$(GAME)/level_generator.cpp \
	$(GAME)/custom_level.cpp \
	$(GAME)/original_exe_data.cpp \
	$(GAME)/audio_resources.cpp \
	$(GAME)/puzzle_background.cpp \
	$(GAME)/puzzle_assets.cpp \
	$(GAME)/gameplay_ui.cpp \
	$(GAME)/background_image.cpp \
	$(GAME)/png_writer.cpp \
	../tools/cepview/blast.cpp

SOURCES := $(EDITOR_SOURCES) $(GAME_SOURCES)

all: origamo_level_editor$(EXE)

origamo_level_editor$(EXE): $(SOURCES)
	$(CXX) $(CXXFLAGS) $(INC) $(SDL_CFLAGS) $(IMAGE_CFLAGS) $^ $(SDL_LIBS) $(IMAGE_LIBS) -o $@

clean:
	rm -f origamo_level_editor origamo_level_editor.exe

.PHONY: all clean
