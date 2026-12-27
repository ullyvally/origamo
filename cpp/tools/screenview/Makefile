CXX ?= g++
CXXFLAGS ?= -std=c++11 -O2 -Wall -Wextra -pedantic

screenview: main.cpp blast.cpp blast.h
	$(CXX) $(CXXFLAGS) main.cpp blast.cpp -o $@

clean:
	rm -f screenview
