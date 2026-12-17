#include <iostream>
#include <string>
#include <vector>

#include "core/registry.h"

int main(int argc, char** argv) {
    const std::vector<std::string> args(argv + 1, argv + argc);
    const auto features = core::all_features();
    for (const auto& feature : features) {
        if (!args.empty() && feature.name == args.front()) {
            return feature.run({args.begin() + 1, args.end()});
        }
    }
    for (const auto& feature : features) {
        std::cout << feature.name << ": " << feature.summary << '\n';
    }
    return args.empty() ? 0 : 1;
}
