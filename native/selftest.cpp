#include <cstdio>

#include "host_selftest.hpp"

int main() {
    try {
        puzzlegpu::run_host_selftests();
    } catch (const std::exception& error) {
        std::fprintf(stderr, "FAIL: %s\n", error.what());
        return 1;
    }
    std::puts("SELFTEST OK");
    return 0;
}
