#include "core/store.h"

#include <filesystem>
#include <fstream>
#include <iterator>
#include <stdexcept>

namespace core {

namespace {
const std::filesystem::path data_dir = ".data";
}

std::optional<std::string> load(const std::string& name) {
    std::ifstream file(data_dir / name, std::ios::binary);
    if (!file) return std::nullopt;
    return std::string(std::istreambuf_iterator<char>(file), {});
}

void save(const std::string& name, const std::string& value) {
    std::filesystem::create_directories(data_dir);
    const auto draft = data_dir / (name + ".tmp");
    {
        std::ofstream file(draft, std::ios::binary);
        file << value;
        if (!file.flush()) throw std::runtime_error("could not save " + name);
    }
    std::filesystem::rename(draft, data_dir / name);
}

}
