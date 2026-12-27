CXX ?= g++
CXXFLAGS ?= -std=c++11 -O2 -Wall -Wextra -pedantic

itmdump: main.cpp ../cepview/blast.cpp ../cepview/blast.h
	$(CXX) $(CXXFLAGS) -I../cepview main.cpp ../cepview/blast.cpp -o $@

clean:
	rm -f itmdump
