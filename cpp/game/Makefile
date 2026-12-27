CXX ?= g++
CXXFLAGS ?= -std=c++11 -O2 -Wall -Wextra -pedantic
INC = -I../tools/cepview
COMMON = app_options.cpp ai_bridge_launch.cpp translation_font.cpp menu_text.cpp menu_translation.cpp quest_text.cpp quest_translation.cpp indexed_frame.cpp resources.cpp original_exe_data.cpp level_generator.cpp startup_paths.cpp app_settings.cpp presentation_scale.cpp settings_overlay.cpp developer_console.cpp menu_leaves.cpp hiscore_screen.cpp random_prelaunch.cpp persistent_state.cpp front_end.cpp puzzle_core.cpp puzzle_runtime.cpp gameplay_ui.cpp navigation_presentations.cpp final_ending.cpp navigation.cpp level_definition.cpp custom_level.cpp puzzle_game.cpp puzzle_background.cpp background_video_policy.cpp performance_trace.cpp shoe_game.cpp audio_resources.cpp sbfm_music.cpp third_party/nuked_opl3/opl3.cpp ../tools/cepview/blast.cpp
WINLIBS = -lopengl32 -lgdi32 -luser32 -lwinmm -lws2_32
PNGLIBS = -lpng -lz
JPEGLIBS = -ljpeg
JPEG_WINLIBS = -Wl,-Bstatic -ljpeg -Wl,-Bdynamic
VIDEO_COMMON = background_video.cpp background_image.cpp enhanced_puzzle_renderer.cpp puzzle_session.cpp game_session.cpp app_controller.cpp indexed_frame_renderer.cpp ai_bridge.cpp ai_driver.cpp
FFMPEG_CFLAGS = $(shell pkg-config --cflags libavformat libavcodec libavutil libswscale)
FFMPEG_LIBS = $(shell pkg-config --libs libavformat libavcodec libavutil libswscale)
all: shoecheck shoe_reference levelcheck core_test framecheck
shoecheck: shoecheck.cpp resources.cpp puzzle_core.cpp ../tools/cepview/blast.cpp
	$(CXX) $(CXXFLAGS) $(INC) $^ -o $@
shoe_reference: shoe_reference.cpp $(COMMON)
	$(CXX) $(CXXFLAGS) $(INC) $^ -o $@
levelcheck: levelcheck.cpp level_definition.cpp custom_level.cpp original_exe_data.cpp audio_resources.cpp resources.cpp ../tools/cepview/blast.cpp
	$(CXX) $(CXXFLAGS) $(INC) $^ -o $@
core_test: core_test.cpp png_writer.cpp puzzle_assets.cpp $(COMMON)
	$(CXX) $(CXXFLAGS) $(INC) $^ $(PNGLIBS) -o $@
framecheck: framecheck.cpp $(COMMON)
	$(CXX) $(CXXFLAGS) $(INC) $^ -o $@
background_image_test: background_image_test.cpp background_image.cpp background_video_policy.cpp
	$(CXX) $(CXXFLAGS) $^ $(JPEGLIBS) -o $@
background_video_test: background_video_test.cpp background_video.cpp background_video_policy.cpp
	$(CXX) $(CXXFLAGS) $(FFMPEG_CFLAGS) $^ $(FFMPEG_LIBS) -pthread -o $@
origamo_puzzle.exe: win32_main.cpp windows_audio.cpp win32_ai_dev_window.cpp $(VIDEO_COMMON) $(COMMON)
	g++.exe $(CXXFLAGS) $(INC) $(FFMPEG_CFLAGS) $^ -mwindows -pthread $(WINLIBS) $(FFMPEG_LIBS) $(JPEG_WINLIBS) -o $@
origamo_puzzle_debug.exe: win32_main.cpp windows_audio.cpp win32_ai_dev_window.cpp $(VIDEO_COMMON) $(COMMON)
	g++.exe -std=c++11 -O0 -g -Wall -Wextra -pedantic $(INC) $(FFMPEG_CFLAGS) $^ -pthread $(WINLIBS) $(FFMPEG_LIBS) $(JPEG_WINLIBS) -o $@
origamo_puzzle_profile.exe: win32_main.cpp windows_audio.cpp win32_ai_dev_window.cpp $(VIDEO_COMMON) $(COMMON)
	g++.exe -std=c++11 -O2 -g -Wall -Wextra -pedantic $(INC) $(FFMPEG_CFLAGS) $^ -pthread $(WINLIBS) $(FFMPEG_LIBS) $(JPEG_WINLIBS) -o $@
origamo_tools: origamo_tools.cpp sound_check.cpp puzzle_assets.cpp puzzle_background.cpp png_writer.cpp level_definition.cpp custom_level.cpp original_exe_data.cpp audio_resources.cpp resources.cpp ../tools/cepview/blast.cpp
	$(CXX) $(CXXFLAGS) $(INC) $^ $(PNGLIBS) -o $@
origamo_tools.exe: origamo_tools.cpp sound_check.cpp windows_audio.cpp puzzle_assets.cpp puzzle_background.cpp png_writer.cpp level_definition.cpp custom_level.cpp original_exe_data.cpp audio_resources.cpp app_settings.cpp performance_trace.cpp sbfm_music.cpp third_party/nuked_opl3/opl3.cpp resources.cpp ../tools/cepview/blast.cpp
	g++.exe $(CXXFLAGS) $(INC) $^ -pthread $(PNGLIBS) -lwinmm -o $@
generate_levels: ../tools/generate_levels.cpp
	$(CXX) $(CXXFLAGS) -Ithird_party/nanosvg $^ -o $@
make_translation_font: ../tools/make_translation_font.cpp resources.cpp ../tools/cepview/blast.cpp
	$(CXX) $(CXXFLAGS) $(INC) $^ -o $@
translation_font_ru: make_translation_font
	./make_translation_font ../../original_files/NTOPAZ11.FNP ../tools/font_sources/terminus-4.49.1/ter-u12n.bdf ../../original_files/enhance/translation/font-map-ru.txt ../../original_files/enhance/translation/NTOPAZ11_RU.FNP
shoe_puzzle.exe: shoe_reference.cpp $(COMMON)
	g++.exe $(CXXFLAGS) $(INC) $^ -o $@
test: core_test
	./core_test
clean:
	rm -f shoecheck shoe_reference levelcheck core_test framecheck background_image_test background_video_test origamo_tools make_translation_font shoe_puzzle.exe origamo_puzzle.exe origamo_puzzle_debug.exe origamo_puzzle_profile.exe origamo_tools.exe generate_levels generate_levels.exe
.PHONY: all test translation_font_ru clean
