CXX := x86_64-w64-mingw32-g++
CXXFLAGS := -std=c++17 -O2 -Wall -Wno-delete-non-virtual-dtor
LDFLAGS := -shared -static-libgcc -static-libstdc++ -Wl,--kill-at
LIBS := -lole32 -luuid -ldxguid

TARGET := amd_fidelityfx_framegeneration_dx12.dll

.PHONY: all clean
all: $(TARGET)

$(TARGET): prism_ffx_fg.cpp prism_ffx_fg.def
	$(CXX) $(CXXFLAGS) $(LDFLAGS) -o $@ prism_ffx_fg.cpp prism_ffx_fg.def $(LIBS)

clean:
	rm -f $(TARGET)
