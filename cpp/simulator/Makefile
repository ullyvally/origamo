CXX ?= g++
CXXFLAGS ?= -std=c++11 -O2 -Wall -Wextra -pedantic
GIT_COMMIT := $(shell git rev-parse --short=12 HEAD 2>/dev/null || echo unavailable)
TOOLFLAGS = -DORIGAMO_GIT_COMMIT=\"$(GIT_COMMIT)\"
GAME = ../game
INC = -I$(GAME) -I../tools/cepview
SHARED = simulation.cpp batch.cpp $(GAME)/level_generator.cpp $(GAME)/puzzle_core.cpp $(GAME)/puzzle_runtime.cpp $(GAME)/puzzle_assets.cpp $(GAME)/level_definition.cpp $(GAME)/custom_level.cpp $(GAME)/original_exe_data.cpp $(GAME)/gameplay_ui.cpp $(GAME)/resources.cpp $(GAME)/audio_resources.cpp ../tools/cepview/blast.cpp
GAME_TEST = $(GAME)/puzzle_game.cpp $(GAME)/puzzle_background.cpp $(GAME)/performance_trace.cpp $(GAME)/random_prelaunch.cpp
TOOLS = origamo_sim_benchmark origamo_sim_stress
ifeq ($(OS),Windows_NT)
NATIVE_LIB = origamo_sim_native.dll
NATIVE_FLAGS = -shared
else
NATIVE_LIB = liborigamo_sim_native.so
NATIVE_FLAGS = -shared -fPIC
endif
all: origamo_sim_test simulator_tests simulator_benchmark $(TOOLS)
origamo_sim_test: smoke.cpp $(SHARED)
	$(CXX) $(CXXFLAGS) $(INC) $^ -pthread -o $@
simulator_tests: tests.cpp $(SHARED) $(GAME_TEST)
	$(CXX) $(CXXFLAGS) $(INC) $^ -pthread -lpng -lz -o $@
simulator_benchmark: benchmark.cpp $(SHARED)
	$(CXX) $(CXXFLAGS) $(INC) $^ -pthread -o $@
origamo_sim_benchmark: batch_benchmark.cpp tool_support.cpp $(SHARED)
	$(CXX) $(CXXFLAGS) $(TOOLFLAGS) $(INC) $^ -pthread -o $@
origamo_sim_stress: batch_stress.cpp tool_support.cpp $(SHARED)
	$(CXX) $(CXXFLAGS) $(TOOLFLAGS) $(INC) $^ -pthread -o $@
placement_coverage: placement_coverage.cpp $(SHARED)
	$(CXX) $(CXXFLAGS) $(INC) $^ -pthread -o $@
benchmark: origamo_sim_benchmark
stress-build: origamo_sim_stress
native: $(NATIVE_LIB)
$(NATIVE_LIB): native_api.cpp native_api.h $(SHARED)
	$(CXX) $(CXXFLAGS) $(NATIVE_FLAGS) $(INC) native_api.cpp $(SHARED) -pthread -o $@
stress: origamo_sim_stress
	./origamo_sim_stress --instances 256 --threads 4 --duration 10 --max-ticks 1000
test: simulator_tests
	./simulator_tests
clean:
	rm -f origamo_sim_test simulator_tests simulator_benchmark simulator_tests_tsan placement_coverage $(TOOLS) $(NATIVE_LIB) benchmark.log stress.log
tsan:
	$(CXX) -std=c++11 -O1 -g -fsanitize=thread -fno-omit-frame-pointer $(INC) tests.cpp $(SHARED) $(GAME_TEST) -pthread -lpng -lz -o simulator_tests_tsan
	./simulator_tests_tsan
.PHONY: all test benchmark stress-build native stress clean tsan
