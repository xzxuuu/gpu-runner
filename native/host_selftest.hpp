#pragma once

#include <array>
#include <cstdint>
#include <stdexcept>
#include <string>

#include "vendor/sally/bip39.cuh"

namespace puzzlegpu {

inline std::string selftest_hex(const uint8_t* data, size_t size) {
    static constexpr char digits[] = "0123456789abcdef";
    std::string result(size * 2, '0');
    for (size_t index = 0; index < size; ++index) {
        result[index * 2] = digits[data[index] >> 4];
        result[index * 2 + 1] = digits[data[index] & 0x0f];
    }
    return result;
}

inline void run_host_selftests() {
    struct Vector {
        std::array<uint8_t, 16> entropy;
        const char* address;
    };
    const std::array<Vector, 4> vectors = {{
        {{{0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
           0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00}},
         "9858effd232b4033e47d90003d41ec34ecaeda94"},
        {{{0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07,
           0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f}},
         "83f1caadabeec2945b73087f803d404f054cc2b7"},
        {{{0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff,
           0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff}},
         "fc2077ca7f403cbeca41b1b0f62d91b5ea631b5e"},
        {{{0x9e, 0x88, 0x5d, 0x95, 0x2a, 0xd3, 0x62, 0xca,
           0xeb, 0x4e, 0xfe, 0x34, 0xa8, 0xe9, 0x1b, 0xd2}},
         "d01d6027860c2e2e37295d3de4b5a5f46f68d52f"},
    }};
    for (const Vector& vector : vectors) {
        uint8_t address[20] = {0};
        uint8_t private_key[32] = {0};
        bip39_to_eth(vector.entropy.data(), 16, nullptr, 0, address, private_key);
        const std::string actual = selftest_hex(address, 20);
        if (actual != vector.address) {
            throw std::runtime_error(
                "BIP39/BIP44 Ethereum vector failed: " + actual + " != " + vector.address);
        }
    }
}

}  // namespace puzzlegpu
