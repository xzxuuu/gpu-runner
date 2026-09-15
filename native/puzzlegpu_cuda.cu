#include <cuda_runtime.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#include "vendor/sally/bip39.cuh"
#include "host_selftest.hpp"

namespace {

constexpr uint16_t kSentinel = 65535u;
constexpr int kWords = 12;
constexpr int kThreads = 128;
constexpr uint64_t kFactorial[13] = {
    1ull, 1ull, 2ull, 6ull, 24ull, 120ull, 720ull,
    5040ull, 40320ull, 362880ull, 3628800ull, 39916800ull, 479001600ull,
};

__device__ __forceinline__ uint64_t factorial_device(int value) {
    uint64_t result = 1;
    for (int factor = 2; factor <= value; ++factor) result *= static_cast<uint64_t>(factor);
    return result;
}

struct TaskDesc {
    uint16_t fixed[kWords];
    uint16_t moving[kWords];
    uint16_t allowed_masks[kWords];
    uint32_t moving_count;
    uint64_t raw_permutations;
    uint64_t expected_orders;
};

struct Candidate {
    uint8_t entropy[16];
    uint32_t task_slot;
    uint64_t rank;
};

struct DeviceMatch {
    int found;
    uint32_t task_slot;
    uint32_t path_slot;
    uint64_t rank;
    uint8_t entropy[16];
    uint8_t address[20];
};

struct HostTask {
    std::string task_id;
    TaskDesc desc{};
};

struct BatchFile {
    std::string manifest_id;
    std::string shard_id;
    std::array<uint8_t, 20> target{};
    uint64_t expected_orders = 0;
    std::vector<std::string> derivation_path_names;
    std::vector<uint32_t> derivation_paths;
    std::vector<uint32_t> derivation_path_lengths;
    uint32_t derivation_path_count = 0;
    std::vector<HostTask> tasks;
};

struct RailPair {
    uint32_t video_index;
    uint16_t blog_mask;
};

struct RailFile {
    std::string model_id;
    std::array<uint8_t, 20> target{};
    std::vector<uint16_t> blogs;
    std::vector<uint16_t> videos;
    std::vector<RailPair> pairs;
};

void cuda_check(cudaError_t status, const char* operation) {
    if (status != cudaSuccess) {
        throw std::runtime_error(std::string(operation) + ": " + cudaGetErrorString(status));
    }
}

std::vector<std::string> split(const std::string& value, char delimiter) {
    std::vector<std::string> result;
    std::stringstream input(value);
    std::string part;
    while (std::getline(input, part, delimiter)) result.push_back(part);
    return result;
}

uint64_t parse_u64(const std::string& value, const char* field) {
    if (value.empty() || !std::all_of(value.begin(), value.end(), [](unsigned char c) {
            return c >= '0' && c <= '9';
        })) {
        throw std::runtime_error(std::string("invalid ") + field);
    }
    size_t consumed = 0;
    const unsigned long long parsed = std::stoull(value, &consumed, 10);
    if (consumed != value.size()) throw std::runtime_error(std::string("invalid ") + field);
    return static_cast<uint64_t>(parsed);
}

std::vector<uint16_t> parse_u16_csv(const std::string& value) {
    std::vector<uint16_t> result;
    if (value.empty()) return result;
    for (const std::string& part : split(value, ',')) {
        const uint64_t parsed = parse_u64(part, "u16 list value");
        if (parsed > std::numeric_limits<uint16_t>::max()) {
            throw std::runtime_error("u16 list value out of range");
        }
        result.push_back(static_cast<uint16_t>(parsed));
    }
    return result;
}

std::vector<uint32_t> parse_derivation_path(const std::string& value) {
    if (value == "m") return {};
    if (value.rfind("m/", 0) != 0) throw std::runtime_error("invalid absolute derivation path");
    const auto parts = split(value.substr(2), '/');
    if (parts.size() != 5) throw std::runtime_error("derivation path must be m or have five components");
    std::vector<uint32_t> result;
    for (const std::string& raw : parts) {
        const bool hardened = !raw.empty() && raw.back() == '\'';
        const std::string digits = hardened ? raw.substr(0, raw.size() - 1) : raw;
        const uint64_t parsed = parse_u64(digits, "derivation path component");
        if (parsed >= 0x80000000ull) throw std::runtime_error("derivation path component out of range");
        result.push_back(static_cast<uint32_t>(parsed) | (hardened ? 0x80000000u : 0u));
    }
    if (result[0] != (44u | 0x80000000u) || result[1] != (60u | 0x80000000u) ||
        (result[2] & 0x80000000u) == 0u || (result[3] & 0x80000000u) != 0u ||
        (result[4] & 0x80000000u) != 0u) {
        throw std::runtime_error("unsupported Ethereum BIP44 derivation path");
    }
    return result;
}

std::array<uint8_t, 20> parse_address(const std::string& value) {
    if (value.size() != 40) throw std::runtime_error("target must be 40 hexadecimal digits");
    std::array<uint8_t, 20> result{};
    for (size_t index = 0; index < result.size(); ++index) {
        const std::string byte = value.substr(index * 2, 2);
        size_t consumed = 0;
        const unsigned long parsed = std::stoul(byte, &consumed, 16);
        if (consumed != 2) throw std::runtime_error("invalid target address hex");
        result[index] = static_cast<uint8_t>(parsed);
    }
    return result;
}

BatchFile load_batch(const std::string& path) {
    std::ifstream input(path);
    if (!input) throw std::runtime_error("cannot open batch file: " + path);
    BatchFile batch;
    std::string line;
    size_t line_number = 0;
    while (std::getline(input, line)) {
        ++line_number;
        if (line.empty()) continue;
        const std::vector<std::string> fields = split(line, '\t');
        if (line_number == 1) {
            if (fields.size() != 7 || fields[0] != "PGBATCH" || fields[1] != "4") {
                throw std::runtime_error("invalid PGBATCH header");
            }
            batch.manifest_id = fields[2];
            batch.shard_id = fields[3];
            batch.target = parse_address(fields[4]);
            batch.expected_orders = parse_u64(fields[5], "expected_orders");
            batch.derivation_path_names = split(fields[6], ';');
            if (batch.derivation_path_names.empty() || batch.derivation_path_names.size() > 16u) {
                throw std::runtime_error("derivation path count must be in 1..16");
            }
            for (const std::string& path_name : batch.derivation_path_names) {
                const auto path = parse_derivation_path(path_name);
                batch.derivation_path_lengths.push_back(static_cast<uint32_t>(path.size()));
                batch.derivation_paths.insert(batch.derivation_paths.end(), path.begin(), path.end());
                batch.derivation_paths.resize(batch.derivation_paths.size() + (5u - path.size()), 0u);
            }
            batch.derivation_path_count = static_cast<uint32_t>(batch.derivation_path_names.size());
            continue;
        }
        if (fields.size() != 7 || fields[0] != "TASK") {
            throw std::runtime_error("invalid task record at line " + std::to_string(line_number));
        }
        HostTask task;
        task.task_id = fields[1];
        task.desc.expected_orders = parse_u64(fields[2], "task expected_orders");
        task.desc.raw_permutations = parse_u64(fields[3], "raw_permutations");
        const auto fixed = parse_u16_csv(fields[4]);
        const auto moving = parse_u16_csv(fields[5]);
        const auto masks = parse_u16_csv(fields[6]);
        if (fixed.size() != kWords || moving.size() != masks.size() || moving.size() > kWords) {
            throw std::runtime_error("invalid task dimensions at line " + std::to_string(line_number));
        }
        const size_t open_count = static_cast<size_t>(std::count(fixed.begin(), fixed.end(), kSentinel));
        if (open_count != moving.size()) {
            throw std::runtime_error("moving-word count does not match open positions at line " + std::to_string(line_number));
        }
        if (std::any_of(fixed.begin(), fixed.end(), [](uint16_t value) {
                return value != kSentinel && value >= 2048u;
            }) || std::any_of(moving.begin(), moving.end(), [](uint16_t value) {
                return value >= 2048u;
            })) {
            throw std::runtime_error("BIP39 word index out of range at line " + std::to_string(line_number));
        }
        if (std::any_of(masks.begin(), masks.end(), [](uint16_t value) {
                return value == 0u || (value & 0xf000u) != 0u;
            })) {
            throw std::runtime_error("invalid allowed-position mask at line " + std::to_string(line_number));
        }
        for (uint16_t mask : masks) {
            for (int position = 0; position < kWords; ++position) {
                if (fixed[position] != kSentinel && (mask & static_cast<uint16_t>(1u << position))) {
                    throw std::runtime_error("allowed mask includes an anchored position at line " + std::to_string(line_number));
                }
            }
        }
        if (task.desc.raw_permutations != kFactorial[moving.size()]) {
            throw std::runtime_error("raw permutation count mismatch at line " + std::to_string(line_number));
        }
        if (task.desc.expected_orders == 0 || task.desc.expected_orders > task.desc.raw_permutations) {
            throw std::runtime_error("task expected_orders out of range at line " + std::to_string(line_number));
        }
        task.desc.moving_count = static_cast<uint32_t>(moving.size());
        for (int index = 0; index < kWords; ++index) {
            task.desc.fixed[index] = fixed[index];
            task.desc.moving[index] = index < static_cast<int>(moving.size()) ? moving[index] : 0u;
            task.desc.allowed_masks[index] = index < static_cast<int>(masks.size()) ? masks[index] : 0u;
        }
        batch.tasks.push_back(task);
    }
    if (batch.tasks.empty()) throw std::runtime_error("batch contains no tasks");
    uint64_t summed = 0;
    for (const HostTask& task : batch.tasks) {
        if (task.desc.expected_orders > std::numeric_limits<uint64_t>::max() - summed) {
            throw std::runtime_error("batch expected_orders overflow");
        }
        summed += task.desc.expected_orders;
    }
    if (summed != batch.expected_orders) throw std::runtime_error("batch expected_orders mismatch");
    return batch;
}

RailFile load_rail(const std::string& path) {
    std::ifstream input(path);
    if (!input) throw std::runtime_error("cannot open rail file: " + path);
    RailFile rail;
    std::string line;
    size_t line_number = 0;
    uint64_t blog_count = 0, video_count = 0, pair_count = 0;
    while (std::getline(input, line)) {
        ++line_number;
        if (line.empty()) continue;
        const std::vector<std::string> fields = split(line, '\t');
        if (line_number == 1) {
            if (fields.size() != 7 || fields[0] != "PGRAIL" || fields[1] != "1") {
                throw std::runtime_error("invalid PGRAIL header");
            }
            rail.model_id = fields[2];
            rail.target = parse_address(fields[3]);
            blog_count = parse_u64(fields[4], "blog count");
            video_count = parse_u64(fields[5], "video count");
            pair_count = parse_u64(fields[6], "pair count");
            continue;
        }
        if (fields.size() == 2 && fields[0] == "BLOG") {
            const auto values = parse_u16_csv(fields[1]);
            if (values.size() != 6) throw std::runtime_error("rail blog row must have six words");
            if (std::any_of(values.begin(), values.end(), [](uint16_t value) { return value >= 2048u; })) {
                throw std::runtime_error("rail blog word index out of range");
            }
            rail.blogs.insert(rail.blogs.end(), values.begin(), values.end());
        } else if (fields.size() == 2 && fields[0] == "VIDEO") {
            const auto values = parse_u16_csv(fields[1]);
            if (values.size() != 6) throw std::runtime_error("rail video row must have six words");
            if (std::any_of(values.begin(), values.end(), [](uint16_t value) { return value >= 2048u; })) {
                throw std::runtime_error("rail video word index out of range");
            }
            rail.videos.insert(rail.videos.end(), values.begin(), values.end());
        } else if (fields.size() == 3 && fields[0] == "PAIR") {
            const uint64_t video = parse_u64(fields[1], "rail pair video index");
            const uint64_t mask = parse_u64(fields[2], "rail pair blog mask");
            if (video >= video_count || mask > 0xfffu || __builtin_popcount(mask) != 6) {
                throw std::runtime_error("invalid rail pair at line " + std::to_string(line_number));
            }
            rail.pairs.push_back({static_cast<uint32_t>(video), static_cast<uint16_t>(mask)});
        } else {
            throw std::runtime_error("invalid rail record at line " + std::to_string(line_number));
        }
    }
    if (rail.model_id.empty() || rail.blogs.size() != blog_count * 6 ||
        rail.videos.size() != video_count * 6 || rail.pairs.size() != pair_count) {
        throw std::runtime_error("rail record counts disagree with header");
    }
    if (blog_count == 0 || video_count == 0 || pair_count == 0 ||
        blog_count > std::numeric_limits<uint32_t>::max() ||
        video_count > std::numeric_limits<uint32_t>::max() ||
        pair_count > std::numeric_limits<uint32_t>::max()) {
        throw std::runtime_error("rail dimensions out of range");
    }
    return rail;
}

__device__ __forceinline__ bool checksum_entropy(
    const uint16_t ids[kWords], uint8_t entropy[16]) {
    uint8_t packed[17] = {0};
    int bit_position = 0;
#pragma unroll
    for (int word = 0; word < kWords; ++word) {
        const uint16_t value = ids[word] & 0x7ffu;
#pragma unroll
        for (int bit = 10; bit >= 0; --bit) {
            packed[bit_position >> 3] |= static_cast<uint8_t>(
                ((value >> bit) & 1u) << (7 - (bit_position & 7)));
            ++bit_position;
        }
    }
#pragma unroll
    for (int index = 0; index < 16; ++index) entropy[index] = packed[index];
    uint8_t digest[32];
    sha256(digest, entropy, 16);
    return (packed[16] >> 4) == (digest[0] >> 4);
}

__global__ void enumerate_and_compact(
    const TaskDesc* tasks,
    uint32_t task_count,
    uint64_t raw_permutations,
    uint64_t global_begin,
    uint64_t global_count,
    Candidate* output,
    uint32_t output_capacity,
    unsigned int* valid_count,
    unsigned long long* allowed_count) {
    const uint64_t first = static_cast<uint64_t>(blockIdx.x) * blockDim.x + threadIdx.x;
    const uint64_t stride = static_cast<uint64_t>(gridDim.x) * blockDim.x;
    for (uint64_t offset = first; offset < global_count; offset += stride) {
        const uint64_t global = global_begin + offset;
        const uint32_t task_slot = static_cast<uint32_t>(global / raw_permutations);
        uint64_t rank = global % raw_permutations;
        const TaskDesc* task = tasks + task_slot;
        uint16_t words[kWords];
        uint16_t pool_words[kWords];
        uint16_t pool_masks[kWords];
        uint8_t pool_occurrences[kWords];
        uint8_t selected_occurrences[kWords];
#pragma unroll
        for (int index = 0; index < kWords; ++index) {
            words[index] = task->fixed[index];
            pool_words[index] = task->moving[index];
            pool_masks[index] = task->allowed_masks[index];
            pool_occurrences[index] = static_cast<uint8_t>(index);
            selected_occurrences[index] = 0xffu;
        }
        bool allowed = true;
        int placed = 0;
#pragma unroll
        for (int position = 0; position < kWords; ++position) {
            if (words[position] != kSentinel) continue;
            const int remaining = static_cast<int>(task->moving_count) - placed;
            const uint64_t divisor = factorial_device(remaining - 1);
            const int choice = static_cast<int>(rank / divisor);
            rank %= divisor;
            const uint16_t selected_word = pool_words[choice];
            const uint16_t selected_mask = pool_masks[choice];
            const uint8_t selected_occurrence = pool_occurrences[choice];
            if ((selected_mask & static_cast<uint16_t>(1u << position)) == 0u) allowed = false;
            words[position] = selected_word;
            selected_occurrences[position] = selected_occurrence;
            for (int shift = choice; shift + 1 < remaining; ++shift) {
                pool_words[shift] = pool_words[shift + 1];
                pool_masks[shift] = pool_masks[shift + 1];
                pool_occurrences[shift] = pool_occurrences[shift + 1];
            }
            ++placed;
        }
        // Factoradic ranks distinguish source occurrences. For equal word IDs,
        // retain only the rank where those occurrences appear in ascending
        // source order, yielding each unique word permutation exactly once.
#pragma unroll
        for (int left = 0; left < kWords; ++left) {
            if (selected_occurrences[left] == 0xffu) continue;
#pragma unroll
            for (int right = left + 1; right < kWords; ++right) {
                if (selected_occurrences[right] == 0xffu) continue;
                if (words[left] == words[right] &&
                    selected_occurrences[left] > selected_occurrences[right]) {
                    allowed = false;
                }
            }
        }
        if (!allowed) continue;
        atomicAdd(allowed_count, 1ull);
        uint8_t entropy[16];
        if (!checksum_entropy(words, entropy)) continue;
        const uint32_t slot = atomicAdd(valid_count, 1u);
        if (slot >= output_capacity) continue;
#pragma unroll
        for (int index = 0; index < 16; ++index) output[slot].entropy[index] = entropy[index];
        output[slot].task_slot = task_slot;
        output[slot].rank = global % raw_permutations;
    }
}

__global__ void enumerate_rail_and_compact(
    const uint16_t* blogs,
    const uint16_t* videos,
    const RailPair* pairs,
    uint32_t pair_count,
    uint64_t global_begin,
    uint64_t global_count,
    Candidate* output,
    uint32_t output_capacity,
    unsigned int* valid_count) {
    const uint64_t first = static_cast<uint64_t>(blockIdx.x) * blockDim.x + threadIdx.x;
    const uint64_t stride = static_cast<uint64_t>(gridDim.x) * blockDim.x;
    for (uint64_t offset = first; offset < global_count; offset += stride) {
        const uint64_t ordinal = global_begin + offset;
        const uint64_t blog_index = ordinal / pair_count;
        const RailPair pair = pairs[ordinal % pair_count];
        uint16_t words[kWords];
        int blog_position = 0, video_position = 0;
#pragma unroll
        for (int position = 0; position < kWords; ++position) {
            if ((pair.blog_mask & static_cast<uint16_t>(1u << position)) != 0u) {
                words[position] = blogs[blog_index * 6u + blog_position++];
            } else {
                words[position] = videos[static_cast<uint64_t>(pair.video_index) * 6u + video_position++];
            }
        }
        uint8_t entropy[16];
        if (!checksum_entropy(words, entropy)) continue;
        const uint32_t slot = atomicAdd(valid_count, 1u);
        if (slot >= output_capacity) continue;
#pragma unroll
        for (int index = 0; index < 16; ++index) output[slot].entropy[index] = entropy[index];
        output[slot].task_slot = 0;
        output[slot].rank = ordinal;
    }
}

__global__ void derive_seeds(const Candidate* candidates, uint32_t count, uint8_t* seeds) {
    const uint32_t first = blockIdx.x * blockDim.x + threadIdx.x;
    const uint32_t stride = gridDim.x * blockDim.x;
    for (uint32_t index = first; index < count; index += stride) {
        bip39_to_seed(candidates[index].entropy, 16, nullptr, 0, seeds + static_cast<size_t>(index) * 64u);
    }
}

__global__ void derive_and_compare(
    const Candidate* candidates,
    const uint8_t* seeds,
    uint32_t count,
    const uint8_t* target,
    const uint32_t* derivation_paths,
    const uint32_t* derivation_path_lengths,
    uint32_t derivation_path_count,
    DeviceMatch* result) {
    const uint32_t first = blockIdx.x * blockDim.x + threadIdx.x;
    const uint32_t stride = gridDim.x * blockDim.x;
    for (uint32_t index = first; index < count; index += stride) {
        if (result->found) return;
        uint8_t address[20], private_key[32];
        for (uint32_t path_slot = 0; path_slot < derivation_path_count; ++path_slot) {
            if (result->found) return;
            const uint32_t* path = derivation_paths + static_cast<size_t>(path_slot) * 5u;
            seed_to_eth_path(seeds + static_cast<size_t>(index) * 64u, path,
                             derivation_path_lengths == nullptr ? 5u : derivation_path_lengths[path_slot],
                             address, private_key);
            bool equal = true;
#pragma unroll
            for (int byte = 0; byte < 20; ++byte) equal = equal && address[byte] == target[byte];
            if (equal && atomicCAS(&result->found, 0, 1) == 0) {
                result->task_slot = candidates[index].task_slot;
                result->path_slot = path_slot;
                result->rank = candidates[index].rank;
#pragma unroll
                for (int byte = 0; byte < 16; ++byte) result->entropy[byte] = candidates[index].entropy[byte];
#pragma unroll
                for (int byte = 0; byte < 20; ++byte) result->address[byte] = address[byte];
            }
        }
    }
}

std::string hex(const uint8_t* data, size_t size) {
    static constexpr char digits[] = "0123456789abcdef";
    std::string result(size * 2, '0');
    for (size_t index = 0; index < size; ++index) {
        result[index * 2] = digits[data[index] >> 4];
        result[index * 2 + 1] = digits[data[index] & 0x0f];
    }
    return result;
}

int run(const BatchFile& input, int device, uint32_t batch_tasks, uint32_t capacity) {
    cuda_check(cudaSetDevice(device), "cudaSetDevice");
    cudaDeviceProp properties{};
    cuda_check(cudaGetDeviceProperties(&properties, device), "cudaGetDeviceProperties");
    std::cerr << "GPU " << device << ": " << properties.name << " sm_"
              << properties.major << properties.minor << "\n";

    uint8_t* device_target = nullptr;
    uint32_t* device_path = nullptr;
    uint32_t* device_path_lengths = nullptr;
    cuda_check(cudaMalloc(&device_target, 20), "cudaMalloc target");
    cuda_check(cudaMemcpy(device_target, input.target.data(), 20, cudaMemcpyHostToDevice), "upload target");
    if (!input.derivation_paths.empty()) {
        cuda_check(cudaMalloc(&device_path, sizeof(uint32_t) * input.derivation_paths.size()), "cudaMalloc path");
        cuda_check(cudaMemcpy(device_path, input.derivation_paths.data(),
                              sizeof(uint32_t) * input.derivation_paths.size(), cudaMemcpyHostToDevice),
                   "upload path");
        cuda_check(cudaMalloc(&device_path_lengths,
                              sizeof(uint32_t) * input.derivation_path_lengths.size()),
                   "cudaMalloc path lengths");
        cuda_check(cudaMemcpy(device_path_lengths, input.derivation_path_lengths.data(),
                              sizeof(uint32_t) * input.derivation_path_lengths.size(),
                              cudaMemcpyHostToDevice), "upload path lengths");
    }

    uint64_t total_allowed = 0;
    uint64_t total_valid = 0;
    DeviceMatch match{};
    bool found = false;
    std::string matched_task;
    const auto started = std::chrono::steady_clock::now();

    for (size_t begin = 0; begin < input.tasks.size() && !found;) {
        const uint64_t raw = input.tasks[begin].desc.raw_permutations;
        size_t end = begin;
        while (end < input.tasks.size() && end - begin < batch_tasks &&
               input.tasks[end].desc.raw_permutations == raw) {
            ++end;
        }
        const uint32_t count = static_cast<uint32_t>(end - begin);
        std::vector<TaskDesc> host_tasks(count);
        uint64_t expected_batch = 0;
        for (uint32_t index = 0; index < count; ++index) {
            host_tasks[index] = input.tasks[begin + index].desc;
            expected_batch += host_tasks[index].expected_orders;
        }

        TaskDesc* device_tasks = nullptr;
        Candidate* device_candidates = nullptr;
        uint8_t* device_seeds = nullptr;
        unsigned int* device_valid = nullptr;
        unsigned long long* device_allowed = nullptr;
        DeviceMatch* device_match = nullptr;
        cuda_check(cudaMalloc(&device_tasks, sizeof(TaskDesc) * count), "cudaMalloc tasks");
        cuda_check(cudaMalloc(&device_candidates, sizeof(Candidate) * capacity), "cudaMalloc candidates");
        cuda_check(cudaMalloc(&device_seeds, static_cast<size_t>(capacity) * 64u), "cudaMalloc seeds");
        cuda_check(cudaMalloc(&device_valid, sizeof(unsigned int)), "cudaMalloc valid count");
        cuda_check(cudaMalloc(&device_allowed, sizeof(unsigned long long)), "cudaMalloc allowed count");
        cuda_check(cudaMalloc(&device_match, sizeof(DeviceMatch)), "cudaMalloc match");
        cuda_check(cudaMemcpy(device_tasks, host_tasks.data(), sizeof(TaskDesc) * count, cudaMemcpyHostToDevice), "upload tasks");
        if (count != 0 && raw > std::numeric_limits<uint64_t>::max() / count) {
            throw std::runtime_error("raw candidate count overflow");
        }
        const uint64_t raw_total = raw * count;
        uint64_t batch_allowed = 0;
        for (uint64_t chunk_begin = 0; chunk_begin < raw_total && !found;) {
            // Limiting raw candidates to output capacity makes compaction
            // overflow impossible even in the pathological case where every
            // candidate has a valid BIP39 checksum.
            const uint64_t chunk_count = std::min<uint64_t>(capacity, raw_total - chunk_begin);
            cuda_check(cudaMemset(device_valid, 0, sizeof(unsigned int)), "reset valid count");
            cuda_check(cudaMemset(device_allowed, 0, sizeof(unsigned long long)), "reset allowed count");
            cuda_check(cudaMemset(device_match, 0, sizeof(DeviceMatch)), "reset match");
            const uint32_t blocks = static_cast<uint32_t>(std::min<uint64_t>(
                65535ull, std::max<uint64_t>(1ull, (chunk_count + 255ull) / 256ull)));
            enumerate_and_compact<<<blocks, 256>>>(
                device_tasks, count, raw, chunk_begin, chunk_count,
                device_candidates, capacity, device_valid, device_allowed);
            cuda_check(cudaGetLastError(), "launch enumerate_and_compact");
            cuda_check(cudaDeviceSynchronize(), "enumerate_and_compact sync");

            unsigned int valid_count = 0;
            unsigned long long allowed_count = 0;
            cuda_check(cudaMemcpy(&valid_count, device_valid, sizeof(valid_count), cudaMemcpyDeviceToHost), "read valid count");
            cuda_check(cudaMemcpy(&allowed_count, device_allowed, sizeof(allowed_count), cudaMemcpyDeviceToHost), "read allowed count");
            if (valid_count > capacity) {
                throw std::runtime_error("candidate compaction overflow invariant failed");
            }

            if (valid_count > 0) {
                const uint32_t crypto_blocks = std::min<uint32_t>(
                    65535u, std::max<uint32_t>(1u, (valid_count + kThreads - 1) / kThreads));
                derive_seeds<<<crypto_blocks, kThreads>>>(device_candidates, valid_count, device_seeds);
                cuda_check(cudaGetLastError(), "launch derive_seeds");
                derive_and_compare<<<crypto_blocks, kThreads>>>(
                    device_candidates, device_seeds, valid_count, device_target, device_path,
                    device_path_lengths, input.derivation_path_count, device_match);
                cuda_check(cudaGetLastError(), "launch derive_and_compare");
                cuda_check(cudaDeviceSynchronize(), "crypto sync");
                cuda_check(cudaMemcpy(&match, device_match, sizeof(match), cudaMemcpyDeviceToHost), "read match");
                found = match.found != 0;
                if (found) {
                    if (match.task_slot >= count) throw std::runtime_error("GPU returned invalid task slot");
                    matched_task = input.tasks[begin + match.task_slot].task_id;
                }
                cuda_check(cudaMemset(device_seeds, 0, static_cast<size_t>(valid_count) * 64u), "scrub seeds");
                cuda_check(cudaMemset(device_candidates, 0, static_cast<size_t>(valid_count) * sizeof(Candidate)), "scrub candidates");
            }
            batch_allowed += allowed_count;
            total_allowed += allowed_count;
            total_valid += valid_count;
            chunk_begin += chunk_count;
        }
        if (!found && batch_allowed != expected_batch) {
            throw std::runtime_error(
                "coverage count mismatch: GPU=" + std::to_string(batch_allowed) +
                " manifest=" + std::to_string(expected_batch));
        }

        cuda_check(cudaMemset(device_match, 0, sizeof(DeviceMatch)), "scrub match");
        // valid_count can shrink between chunks. Scrub the complete buffers so
        // entropy and BIP39 seeds from an earlier, fuller chunk do not survive
        // in reusable device allocations after this shard finishes.
        cuda_check(cudaMemset(device_seeds, 0, static_cast<size_t>(capacity) * 64u),
                   "scrub complete seed buffer");
        cuda_check(cudaMemset(device_candidates, 0,
                              static_cast<size_t>(capacity) * sizeof(Candidate)),
                   "scrub complete candidate buffer");
        cudaFree(device_match);
        cudaFree(device_allowed);
        cudaFree(device_valid);
        cudaFree(device_seeds);
        cudaFree(device_candidates);
        cudaFree(device_tasks);
        begin = end;
    }
    cuda_check(cudaMemset(device_target, 0, 20), "scrub target");
    cudaFree(device_target);
    cudaFree(device_path);
    cudaFree(device_path_lengths);

    const double elapsed = std::chrono::duration<double>(
        std::chrono::steady_clock::now() - started).count();
    if (found) {
        if (match.path_slot >= input.derivation_path_names.size()) {
            throw std::runtime_error("GPU returned invalid derivation path slot");
        }
        std::cout << "MATCH\t" << matched_task << "\t" << match.rank << "\t"
                  << hex(match.entropy, 16) << "\t" << hex(match.address, 20) << "\t"
                  << input.derivation_path_names[match.path_slot] << "\n";
        std::cout << "RESULT\tmatch\t" << total_allowed << "\t" << total_valid
                  << "\t" << elapsed << "\n";
        return 0;
    }
    if (total_allowed != input.expected_orders) {
        throw std::runtime_error("final coverage count does not match batch header");
    }
    std::cout << "RESULT\tno_match\t" << total_allowed << "\t" << total_valid
              << "\t" << elapsed << "\n";
    return 1;
}

int run_rail(
    const RailFile& input, uint64_t start, uint64_t stop, int device, uint32_t capacity) {
    if (stop <= start) throw std::runtime_error("rail range must be positive");
    if (input.pairs.empty() || input.blogs.size() % 6 != 0) {
        throw std::runtime_error("invalid rail dimensions");
    }
    const uint64_t blog_count = input.blogs.size() / 6;
    if (blog_count > std::numeric_limits<uint64_t>::max() / input.pairs.size()) {
        throw std::runtime_error("rail total overflow");
    }
    const uint64_t total = blog_count * input.pairs.size();
    if (stop > total) throw std::runtime_error("rail stop exceeds model total");

    cuda_check(cudaSetDevice(device), "cudaSetDevice");
    cudaDeviceProp properties{};
    cuda_check(cudaGetDeviceProperties(&properties, device), "cudaGetDeviceProperties");
    std::cerr << "GPU " << device << ": " << properties.name << " sm_"
              << properties.major << properties.minor << "\n";

    uint16_t* device_blogs = nullptr;
    uint16_t* device_videos = nullptr;
    RailPair* device_pairs = nullptr;
    uint8_t* device_target = nullptr;
    uint32_t* device_path = nullptr;
    Candidate* device_candidates = nullptr;
    uint8_t* device_seeds = nullptr;
    unsigned int* device_valid = nullptr;
    DeviceMatch* device_match = nullptr;
    cuda_check(cudaMalloc(&device_blogs, input.blogs.size() * sizeof(uint16_t)), "cudaMalloc rail blogs");
    cuda_check(cudaMalloc(&device_videos, input.videos.size() * sizeof(uint16_t)), "cudaMalloc rail videos");
    cuda_check(cudaMalloc(&device_pairs, input.pairs.size() * sizeof(RailPair)), "cudaMalloc rail pairs");
    cuda_check(cudaMalloc(&device_target, 20), "cudaMalloc rail target");
    cuda_check(cudaMalloc(&device_path, sizeof(uint32_t) * 5u), "cudaMalloc rail path");
    cuda_check(cudaMalloc(&device_candidates, sizeof(Candidate) * capacity), "cudaMalloc rail candidates");
    cuda_check(cudaMalloc(&device_seeds, static_cast<size_t>(capacity) * 64u), "cudaMalloc rail seeds");
    cuda_check(cudaMalloc(&device_valid, sizeof(unsigned int)), "cudaMalloc rail valid count");
    cuda_check(cudaMalloc(&device_match, sizeof(DeviceMatch)), "cudaMalloc rail match");
    cuda_check(cudaMemcpy(device_blogs, input.blogs.data(), input.blogs.size() * sizeof(uint16_t), cudaMemcpyHostToDevice), "upload rail blogs");
    cuda_check(cudaMemcpy(device_videos, input.videos.data(), input.videos.size() * sizeof(uint16_t), cudaMemcpyHostToDevice), "upload rail videos");
    cuda_check(cudaMemcpy(device_pairs, input.pairs.data(), input.pairs.size() * sizeof(RailPair), cudaMemcpyHostToDevice), "upload rail pairs");
    cuda_check(cudaMemcpy(device_target, input.target.data(), 20, cudaMemcpyHostToDevice), "upload rail target");
    const uint32_t host_default_path[5] = {
        44u | 0x80000000u, 60u | 0x80000000u, 0x80000000u, 0u, 0u};
    cuda_check(cudaMemcpy(device_path, host_default_path, sizeof(host_default_path),
                          cudaMemcpyHostToDevice), "upload rail path");

    uint64_t total_valid = 0;
    uint64_t processed = 0;
    DeviceMatch match{};
    bool found = false;
    const auto started = std::chrono::steady_clock::now();
    for (uint64_t chunk_begin = start; chunk_begin < stop && !found;) {
        const uint64_t chunk_count = std::min<uint64_t>(capacity, stop - chunk_begin);
        cuda_check(cudaMemset(device_valid, 0, sizeof(unsigned int)), "reset rail valid count");
        cuda_check(cudaMemset(device_match, 0, sizeof(DeviceMatch)), "reset rail match");
        const uint32_t blocks = static_cast<uint32_t>(std::min<uint64_t>(
            65535ull, std::max<uint64_t>(1ull, (chunk_count + 255ull) / 256ull)));
        enumerate_rail_and_compact<<<blocks, 256>>>(
            device_blogs, device_videos, device_pairs,
            static_cast<uint32_t>(input.pairs.size()), chunk_begin, chunk_count,
            device_candidates, capacity, device_valid);
        cuda_check(cudaGetLastError(), "launch enumerate_rail_and_compact");
        cuda_check(cudaDeviceSynchronize(), "enumerate_rail_and_compact sync");
        unsigned int valid_count = 0;
        cuda_check(cudaMemcpy(&valid_count, device_valid, sizeof(valid_count), cudaMemcpyDeviceToHost), "read rail valid count");
        if (valid_count > capacity) throw std::runtime_error("rail compaction overflow invariant failed");
        if (valid_count > 0) {
            const uint32_t crypto_blocks = std::min<uint32_t>(
                65535u, std::max<uint32_t>(1u, (valid_count + kThreads - 1) / kThreads));
            derive_seeds<<<crypto_blocks, kThreads>>>(device_candidates, valid_count, device_seeds);
            cuda_check(cudaGetLastError(), "launch rail derive_seeds");
            const uint32_t* no_path_lengths = nullptr;
            derive_and_compare<<<crypto_blocks, kThreads>>>(
                device_candidates, device_seeds, valid_count, device_target, device_path,
                no_path_lengths, 1u, device_match);
            cuda_check(cudaGetLastError(), "launch rail derive_and_compare");
            cuda_check(cudaDeviceSynchronize(), "rail crypto sync");
            cuda_check(cudaMemcpy(&match, device_match, sizeof(match), cudaMemcpyDeviceToHost), "read rail match");
            found = match.found != 0;
            cuda_check(cudaMemset(device_seeds, 0, static_cast<size_t>(valid_count) * 64u), "scrub rail seeds");
            cuda_check(cudaMemset(device_candidates, 0, static_cast<size_t>(valid_count) * sizeof(Candidate)), "scrub rail candidates");
        }
        total_valid += valid_count;
        processed += chunk_count;
        chunk_begin += chunk_count;
    }

    cuda_check(cudaMemset(device_match, 0, sizeof(DeviceMatch)), "scrub rail match");
    cuda_check(cudaMemset(device_seeds, 0, static_cast<size_t>(capacity) * 64u), "scrub complete rail seed buffer");
    cuda_check(cudaMemset(device_candidates, 0, static_cast<size_t>(capacity) * sizeof(Candidate)), "scrub complete rail candidate buffer");
    cuda_check(cudaMemset(device_target, 0, 20), "scrub rail target");
    cudaFree(device_match);
    cudaFree(device_valid);
    cudaFree(device_seeds);
    cudaFree(device_candidates);
    cudaFree(device_target);
    cudaFree(device_path);
    cudaFree(device_pairs);
    cudaFree(device_videos);
    cudaFree(device_blogs);

    const double elapsed = std::chrono::duration<double>(
        std::chrono::steady_clock::now() - started).count();
    const uint64_t enumerated = processed;
    if (found) {
        std::cout << "MATCH\trail\t" << match.rank << "\t"
                  << hex(match.entropy, 16) << "\t" << hex(match.address, 20) << "\n";
        std::cout << "RESULT\tmatch\t" << enumerated << "\t" << total_valid
                  << "\t" << elapsed << "\n";
        return 0;
    }
    std::cout << "RESULT\tno_match\t" << enumerated << "\t" << total_valid
              << "\t" << elapsed << "\n";
    return 1;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        std::string batch_path;
        std::string rail_path;
        uint64_t rail_start = 0, rail_stop = 0;
        int device = 0;
        uint32_t batch_tasks = 16;
        uint32_t capacity = 1u << 20;
        bool selftest_only = false;
        for (int index = 1; index < argc; ++index) {
            const std::string argument = argv[index];
            if (argument == "--batch" && index + 1 < argc) batch_path = argv[++index];
            else if (argument == "--rail" && index + 1 < argc) rail_path = argv[++index];
            else if (argument == "--start" && index + 1 < argc) rail_start = parse_u64(argv[++index], "start");
            else if (argument == "--stop" && index + 1 < argc) rail_stop = parse_u64(argv[++index], "stop");
            else if (argument == "--device" && index + 1 < argc) {
                const uint64_t value = parse_u64(argv[++index], "device");
                if (value > static_cast<uint64_t>(std::numeric_limits<int>::max())) {
                    throw std::runtime_error("device out of range");
                }
                device = static_cast<int>(value);
            } else if (argument == "--batch-tasks" && index + 1 < argc) {
                const uint64_t value = parse_u64(argv[++index], "batch-tasks");
                if (value > std::numeric_limits<uint32_t>::max()) {
                    throw std::runtime_error("batch-tasks out of range");
                }
                batch_tasks = static_cast<uint32_t>(value);
            } else if (argument == "--capacity" && index + 1 < argc) {
                const uint64_t value = parse_u64(argv[++index], "capacity");
                if (value > std::numeric_limits<uint32_t>::max()) {
                    throw std::runtime_error("capacity out of range");
                }
                capacity = static_cast<uint32_t>(value);
            }
            else if (argument == "--selftest") selftest_only = true;
            else throw std::runtime_error("unknown or incomplete argument: " + argument);
        }
        puzzlegpu::run_host_selftests();
        if (selftest_only) {
            std::cout << "SELFTEST OK\n";
            return 0;
        }
        if (!batch_path.empty() && !rail_path.empty()) throw std::runtime_error("--batch and --rail are mutually exclusive");
        if (batch_tasks == 0 || capacity == 0) throw std::runtime_error("batch sizing must be positive");
        if (!rail_path.empty()) return run_rail(load_rail(rail_path), rail_start, rail_stop, device, capacity);
        if (batch_path.empty()) throw std::runtime_error("--batch or --rail is required");
        return run(load_batch(batch_path), device, batch_tasks, capacity);
    } catch (const std::exception& error) {
        // The Batch renderer guarantees one task per GPU VM. Destroying this
        // process's CUDA context on an error is therefore safe and prevents a
        // failed key-search process from leaving sensitive allocations behind.
        cudaDeviceReset();
        std::cerr << "ERROR: " << error.what() << "\n";
        return 2;
    }
}
