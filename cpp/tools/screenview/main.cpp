#include "blast.h"

#include <algorithm>
#include <cctype>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
uint16_t le16(const unsigned char *p) { return uint16_t(p[0] | uint16_t(p[1]) << 8); }
uint32_t le32(const unsigned char *p) { return uint32_t(p[0]) | uint32_t(p[1]) << 8 |
    uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24; }

std::vector<unsigned char> readFile(const std::string &path) {
    std::ifstream f(path.c_str(), std::ios::binary);
    if (!f) throw std::runtime_error("cannot open " + path);
    f.seekg(0, std::ios::end); const std::streamoff length = f.tellg(); f.seekg(0);
    if (length < 0 || uint64_t(length) > std::numeric_limits<std::size_t>::max())
        throw std::runtime_error("invalid file length: " + path);
    std::vector<unsigned char> data(static_cast<std::size_t>(length));
    if (!data.empty()) f.read(reinterpret_cast<char *>(&data[0]), length);
    if (!f) throw std::runtime_error("cannot read " + path);
    return data;
}

std::string archiveKey(const std::string &name) {
    if (name.size() > 12) throw std::runtime_error("GL00 member name exceeds 12 bytes");
    std::string key(12, '\0');
    for (std::size_t i = 0; i < name.size(); ++i) {
        unsigned char c = static_cast<unsigned char>(name[i]);
        key[i] = (c >= 'a' && c <= 'z') ? char(c - 0x20) : char(c);
    }
    return key;
}

std::vector<unsigned char> storedMember(const std::string &path, const std::string &name) {
    const std::vector<unsigned char> archive = readFile(path);
    if (archive.size() < 2) throw std::runtime_error("GL00 header is truncated");
    const uint16_t count = le16(&archive[0]);
    if (archive.size() < 2u + std::size_t(count) * 20u)
        throw std::runtime_error("GL00 directory is truncated");
    const std::string wanted = archiveKey(name);
    for (uint16_t i = 0; i < count; ++i) {
        const unsigned char *entry = &archive[2u + std::size_t(i) * 20u];
        if (!std::equal(wanted.begin(), wanted.end(), entry)) continue;
        const uint32_t length = le32(entry + 12), offset = le32(entry + 16);
        if (offset > archive.size() || length > archive.size() - offset)
            throw std::runtime_error("GL00 member extent is outside archive");
        return std::vector<unsigned char>(archive.begin() + offset,
                                          archive.begin() + offset + length);
    }
    throw std::runtime_error("member not found: " + name);
}

struct Input { const unsigned char *next; unsigned left; };
unsigned blastInput(void *opaque, unsigned char **data) {
    Input *in = static_cast<Input *>(opaque); *data = const_cast<unsigned char *>(in->next);
    const unsigned available = in->left; in->next += available; in->left = 0; return available;
}
int blastOutput(void *opaque, unsigned char *data, unsigned size) {
    std::vector<unsigned char> *out = static_cast<std::vector<unsigned char> *>(opaque);
    out->insert(out->end(), data, data + size); return 0;
}

std::vector<unsigned char> expand(const std::vector<unsigned char> &stored) {
    if (stored.size() < 6) throw std::runtime_error("compressed member is shorter than framing");
    const uint32_t expected = le32(&stored[0]);
    if (stored.size() - 4 > std::numeric_limits<unsigned>::max())
        throw std::runtime_error("compressed member is too large");
    Input in = {&stored[4], static_cast<unsigned>(stored.size() - 4)};
    std::vector<unsigned char> out; out.reserve(expected);
    const int result = blast(blastInput, &in, blastOutput, &out, 0, 0);
    if (result != 0) throw std::runtime_error("PKWARE DCL expansion failed, code " + std::to_string(result));
    if (out.size() != expected) throw std::runtime_error("expanded size does not match member prefix");
    return out;
}

std::string imageKey(const std::string &name) {
    if (name.size() > 8) throw std::runtime_error("CEP image key exceeds 8 bytes");
    std::string key(8, ' '); std::copy(name.begin(), name.end(), key.begin()); return key;
}

struct Image { uint16_t width, height; const unsigned char *stream, *end; };
Image resolveImage(const std::vector<unsigned char> &bundle, const std::string &name) {
    if (bundle.size() < 6) throw std::runtime_error("CEP bundle header is truncated");
    const uint16_t count = le16(&bundle[4]);
    const std::size_t base = 6u + std::size_t(count) * 12u;
    if (base > bundle.size()) throw std::runtime_error("CEP bundle directory is truncated");
    const std::string wanted = imageKey(name);
    for (uint16_t i = 0; i < count; ++i) {
        if (!std::equal(wanted.begin(), wanted.end(), bundle.begin() + 6u + std::size_t(i) * 8u)) continue;
        const uint32_t relative = le32(&bundle[6u + std::size_t(count) * 8u + std::size_t(i) * 4u]);
        const std::size_t offset = base + relative;
        std::size_t end = bundle.size();
        if (i + 1 < count) end = base + le32(&bundle[6u + std::size_t(count) * 8u + std::size_t(i + 1) * 4u]);
        if (offset > end || end > bundle.size() || end - offset < 20)
            throw std::runtime_error("CEP image extent/header is invalid");
        Image image = {le16(&bundle[offset]), le16(&bundle[offset + 2]), &bundle[offset + 18], &bundle[end]};
        if (!image.width || !image.height) throw std::runtime_error("CEP image has zero dimensions");
        return image;
    }
    throw std::runtime_error("CEP image key not found: " + name);
}

std::vector<unsigned char> decodeRle(const Image &image) {
    const std::size_t expected = std::size_t(image.width) * image.height;
    std::vector<unsigned char> pixels; pixels.reserve(expected);
    const unsigned char *p = image.stream;
    for (uint16_t row = 0; row < image.height; ++row) {
        const std::size_t rowStart = pixels.size();
        while (pixels.size() - rowStart < image.width) {
            if (p >= image.end) throw std::runtime_error("CEP stream ends inside row");
            const unsigned control = *p++;
            if (control == 0x7e) throw std::runtime_error("CEP row marker occurs before declared width");
            if (control & 0x80) {
                const unsigned count = 257u - control;
                if (p >= image.end) throw std::runtime_error("CEP repeat packet lacks value");
                if (pixels.size() - rowStart + count > image.width) throw std::runtime_error("CEP repeat packet crosses row width");
                pixels.insert(pixels.end(), count, *p++);
            } else {
                const unsigned count = control + 1u;
                if (std::size_t(image.end - p) < count) throw std::runtime_error("CEP literal packet is truncated");
                if (pixels.size() - rowStart + count > image.width) throw std::runtime_error("CEP literal packet crosses row width");
                pixels.insert(pixels.end(), p, p + count); p += count;
            }
        }
        if (p >= image.end || *p++ != 0x7e) throw std::runtime_error("CEP row lacks 0x7e marker");
        if (row + 1 == image.height) {
            if (p >= image.end || *p++ != 0x7f) throw std::runtime_error("CEP final marker is not 0x7e 0x7f");
        } else if (p < image.end && *p == 0x7f) {
            throw std::runtime_error("CEP terminator occurs before declared height");
        }
    }
    if (p != image.end) throw std::runtime_error("CEP image has trailing bytes after terminator");
    if (pixels.size() != expected) throw std::runtime_error("decoded pixel count mismatch");
    return pixels;
}

void writePpm(const std::string &path, uint16_t width, uint16_t height,
              const std::vector<unsigned char> &pixels, const std::vector<unsigned char> &palette) {
    if (palette.size() != 768) throw std::runtime_error("palette must expand to exactly 768 bytes");
    if (*std::max_element(palette.begin(), palette.end()) > 63)
        throw std::runtime_error("palette channel exceeds VGA six-bit range 0..63");
    std::ofstream f(path.c_str(), std::ios::binary);
    if (!f) throw std::runtime_error("cannot create " + path);
    f << "P6\n" << width << ' ' << height << "\n255\n";
    for (std::size_t i = 0; i < pixels.size(); ++i) {
        const std::size_t c = std::size_t(pixels[i]) * 3;
        const unsigned char rgb[3] = {static_cast<unsigned char>(palette[c] * 4),
                                      static_cast<unsigned char>(palette[c + 1] * 4),
                                      static_cast<unsigned char>(palette[c + 2] * 4)};
        f.write(reinterpret_cast<const char *>(rgb), 3);
    }
    if (!f) throw std::runtime_error("cannot write " + path);
}
} // namespace

int main(int argc, char **argv) {
    if (argc != 3) {
        std::cerr << "usage: screenview ORIGINAL_FILES_DIRECTORY OUTPUT.ppm\n";
        return 2;
    }
    try {
        const std::string root = argv[1];
        const std::string cepArchive = root + "/GL00_CEP.012";
        const std::string palArchive = root + "/GL00_PAL.000";
        std::vector<unsigned char> frame;
        frame.reserve(640u * 400u);
        for (unsigned band = 0; band != 4; ++band) {
            const std::string member = "TITLE" + std::to_string(band) + ".CEP";
            const std::vector<unsigned char> bundle = expand(storedMember(cepArchive, member));
            const Image image = resolveImage(bundle, "1");
            if (image.width != 640 || image.height != 100)
                throw std::runtime_error(member + " is not the evidenced 640x100 title band");
            const std::vector<unsigned char> pixels = decodeRle(image);
            frame.insert(frame.end(), pixels.begin(), pixels.end());
        }
        const std::vector<unsigned char> palette = expand(storedMember(palArchive, "ETITLE.PAL"));
        writePpm(argv[2], 640, 400, frame, palette);
        std::cout << "reconstructed TITLE0.CEP..TITLE3.CEP at (0,0), (0,100), "
                     "(0,200), (0,300) with ETITLE.PAL to " << argv[2] << '\n';
    } catch (const std::exception &e) {
        std::cerr << "screenview: " << e.what() << '\n'; return 1;
    }
    return 0;
}
