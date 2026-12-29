// SOFTDRINK 2K28 PS5 - Xbox disc images and the game folder (see hub_install.h).
#include "hub_install.h"

#include <fcntl.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>

#include <algorithm>
#include <cctype>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <set>

extern "C" {
// port_common.c: whether these bytes are the default.xbe this program was translated from.
int port_supported_xbe(const void* data, size_t size);
}

namespace softdrink::hub::install {

namespace {

constexpr char kMagic[] = "MICROSOFT*XBOX*MEDIA";  // 20 letters, at 0x10000 into the game partition
constexpr uint64_t kSector = 2048;
// Where the game partition starts: an extracted image, then the dumps that keep the video partition in front.
constexpr uint64_t kBases[] = {0, 0x18300000ull, 0x0FD90000ull, 0x02080000ull, 0x89D80000ull};

bool ReadAt(int fd, uint64_t off, void* buf, size_t n) {
  auto* p = static_cast<uint8_t*>(buf);
  while (n) {
    const ssize_t got = pread(fd, p, n, off_t(off));
    if (got < 0 && errno == EINTR) continue;
    if (got <= 0) return false;
    p += got, off += uint64_t(got), n -= size_t(got);
  }
  return true;
}

uint32_t Le32(const uint8_t* p) { return uint32_t(p[0]) | uint32_t(p[1]) << 8 | uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24; }
uint32_t Le16(const uint8_t* p) { return uint32_t(p[0]) | uint32_t(p[1]) << 8; }

std::string Lower(std::string s) {
  for (char& c : s) c = char(std::tolower(static_cast<unsigned char>(c)));
  return s;
}

// A directory of the disc: a table of entries linked as a tree. An entry is left, right (16 bits each, in units of 4
// bytes from the table's start; 0: none), first sector, size, attributes, the name's length, the name.
bool Walk(int fd, uint64_t base, uint32_t sector, uint32_t size, const std::string& prefix, Iso* iso, int depth) {
  if (!size) return true;  // an empty folder
  if (size > (8u << 20) || depth > 24) return false;
  std::vector<uint8_t> d(size);
  if (!ReadAt(fd, base + uint64_t(sector) * kSector, d.data(), size)) return false;
  std::vector<uint32_t> todo{0};
  std::set<uint32_t> seen;
  while (!todo.empty()) {
    const uint32_t o = todo.back();
    todo.pop_back();
    if (o + 14 > size || !seen.insert(o).second) continue;
    const uint32_t l = Le16(&d[o]), r = Le16(&d[o + 2]);
    if (l == 0xFFFF) continue;  // padding to the end of a sector
    const uint32_t first = Le32(&d[o + 4]), bytes = Le32(&d[o + 8]);
    const uint8_t attr = d[o + 12], len = d[o + 13];
    if (o + 14 + len > size || !len) return false;
    const std::string name(reinterpret_cast<const char*>(&d[o + 14]), len);
    if (name.find('/') != std::string::npos || name.find('\\') != std::string::npos || name == "." || name == "..")
      return false;  // (a name must stay inside the game folder)
    if (l) todo.push_back(l * 4);
    if (r && r != 0xFFFF) todo.push_back(r * 4);
    if (attr & 0x10) {
      if (!Walk(fd, base, first, bytes, prefix + name + "/", iso, depth + 1)) return false;
    } else {
      iso->files.push_back({prefix + name, base + uint64_t(first) * kSector, bytes});
      iso->total += bytes;
    }
    if (iso->files.size() > 200000) return false;
  }
  return true;
}

bool WriteAll(int fd, const uint8_t* p, size_t n) {
  while (n) {
    const ssize_t put = write(fd, p, n);
    if (put < 0 && errno == EINTR) continue;
    if (put <= 0) return false;
    p += put, n -= size_t(put);
  }
  return true;
}

}  // namespace

std::vector<fs::directory_entry> ListDir(const fs::path& dir) {
  std::vector<fs::directory_entry> out;
  std::error_code ec;
  for (fs::directory_iterator it(dir, ec), end; !ec && it != end; it.increment(ec)) out.push_back(*it);
  return out;
}

std::string Bytes(uint64_t n) {
  char buf[32];
  if (n >= (1ull << 30)) std::snprintf(buf, sizeof(buf), "%.1f GB", double(n) / double(1ull << 30));
  else if (n >= (1ull << 20)) std::snprintf(buf, sizeof(buf), "%.0f MB", double(n) / double(1ull << 20));
  else std::snprintf(buf, sizeof(buf), "%.0f KB", double(n) / 1024.0);
  return buf;
}

uint64_t FolderBytes(const fs::path& dir, uint32_t* files) {
  uint64_t total = 0;
  uint32_t n = 0;
  std::error_code ec;
  for (fs::recursive_directory_iterator it(dir, ec), end; !ec && it != end; it.increment(ec)) {
    if (it->is_regular_file(ec)) total += it->file_size(ec), ++n;
  }
  if (files) *files = n;
  return total;
}

bool CopyInto(const fs::path& from, const fs::path& to) {
  std::error_code ec;
  fs::create_directories(to, ec);
  if (ec) return false;
  for (const auto& e : ListDir(from)) {
    std::error_code ec2;
    fs::copy(e.path(), to / e.path().filename(), fs::copy_options::recursive | fs::copy_options::overwrite_existing,
             ec2);
    if (ec2) return false;
  }
  return true;
}

bool OpenIso(const fs::path& file, Iso* out) {
  const int fd = open(file.string().c_str(), O_RDONLY);
  if (fd < 0) return false;
  Iso iso;
  iso.file = file;
  struct stat st {};
  if (fstat(fd, &st) == 0) iso.bytes = uint64_t(st.st_size);
  bool found = false;
  for (const uint64_t base : kBases) {
    uint8_t vd[32];
    if (iso.bytes < base + 0x10000 + sizeof(vd) || !ReadAt(fd, base + 0x10000, vd, sizeof(vd))) continue;
    if (std::memcmp(vd, kMagic, 20) != 0) continue;
    found = Walk(fd, base, Le32(vd + 20), Le32(vd + 24), "", &iso, 0);
    break;
  }
  if (found) {
    // default.xbe: the game's program. Checked against the one this app was made from, and copied last.
    const auto xbe = std::find_if(iso.files.begin(), iso.files.end(),
                                  [](const IsoFile& f) { return Lower(f.path) == "default.xbe"; });
    if (xbe != iso.files.end()) {
      iso.has_xbe = true;
      if (xbe->size > 0 && xbe->size < (64u << 20)) {
        std::vector<uint8_t> data(xbe->size);
        if (ReadAt(fd, xbe->offset, data.data(), data.size())) iso.xbe_ok = port_supported_xbe(data.data(), data.size()) != 0;
      }
      std::rotate(xbe, xbe + 1, iso.files.end());
    }
  }
  close(fd);
  if (!found) return false;
  *out = std::move(iso);
  return true;
}

std::vector<Iso> FindIsos(const std::vector<fs::path>& places) {
  std::vector<Iso> out;
  std::set<std::string> seen;
  auto look = [&](const fs::path& dir, int depth, auto&& self) -> void {
    for (const auto& e : ListDir(dir)) {
      std::error_code ec;
      if (e.is_directory(ec)) {
        if (depth < 1 && e.path().filename().string().rfind(".", 0) != 0) self(e.path(), depth + 1, self);
        continue;
      }
      const std::string ext = Lower(e.path().extension().string());
      if (ext != ".iso" && ext != ".xiso") continue;
      if (!seen.insert(e.path().string()).second) continue;
      Iso iso;
      if (OpenIso(e.path(), &iso)) out.push_back(std::move(iso));
    }
  };
  for (const fs::path& p : places) look(p, 0, look);
  std::stable_sort(out.begin(), out.end(), [](const Iso& a, const Iso& b) { return a.xbe_ok > b.xbe_ok; });
  return out;
}

State Look(const fs::path& game) {
  State s;
  const fs::path xbe = game / "default.xbe";
  struct stat st {};
  if (stat(xbe.string().c_str(), &st) != 0 || st.st_size <= 0 || st.st_size > (64 << 20)) return s;
  s.xbe = true;
  std::vector<uint8_t> data(size_t(st.st_size));
  const int fd = open(xbe.string().c_str(), O_RDONLY);
  if (fd >= 0) {
    if (ReadAt(fd, 0, data.data(), data.size())) s.xbe_ok = port_supported_xbe(data.data(), data.size()) != 0;
    close(fd);
  }
  s.bytes = FolderBytes(game, &s.files);
  return s;
}

void Install(const Iso& iso, const fs::path& game, Progress* p) {
  auto fail = [&](std::string why) {
    std::lock_guard l(p->m);
    p->ok = false;
    p->result = std::move(why);
  };
  p->done = 0;
  p->total = iso.total;
  p->file_no = 0;
  p->file_count = uint32_t(iso.files.size());
  p->running = true;
  bool ok = false;
  do {
    std::error_code ec;
    fs::create_directories(game, ec);
    if (ec) {
      fail("The game folder couldn't be made on this PS5.");
      break;
    }
    struct statvfs vfs {};
    if (statvfs(game.string().c_str(), &vfs) == 0) {
      const uint64_t have = uint64_t(vfs.f_bavail) * uint64_t(vfs.f_frsize) + FolderBytes(game);
      if (have < iso.total + (64ull << 20)) {
        fail("There isn't enough room on this PS5: the game needs " + Bytes(iso.total) + " and " + Bytes(have) +
             " is free.");
        break;
      }
    }
    const int in = open(iso.file.string().c_str(), O_RDONLY);
    if (in < 0) {
      fail("The ISO can't be opened any more. Is the drive still plugged in?");
      break;
    }
    // Without its program the folder is not an installed game: gone first, written last.
    for (const auto& e : ListDir(game))
      if (Lower(e.path().filename().string()) == "default.xbe") fs::remove(e.path(), ec);
    std::vector<uint8_t> buf(4u << 20);
    bool bad = false;
    for (const IsoFile& f : iso.files) {
      if (p->cancel) break;
      p->SetFile(f.path);
      p->file_no++;
      const fs::path dest = game / fs::path(f.path);
      fs::create_directories(dest.parent_path(), ec);
      const int outfd = open(dest.string().c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0666);
      if (outfd < 0) {
        fail("A file couldn't be written on this PS5: " + f.path);
        bad = true;
        break;
      }
      uint64_t left = f.size, at = f.offset;
      while (left && !p->cancel) {
        const size_t n = size_t(std::min<uint64_t>(left, buf.size()));
        if (!ReadAt(in, at, buf.data(), n)) {
          fail("The ISO couldn't be read all the way through (" + f.path + "). Copy it to the drive again.");
          bad = true;
          break;
        }
        if (!WriteAll(outfd, buf.data(), n)) {
          fail("This PS5 ran out of room, or the file couldn't be written: " + f.path);
          bad = true;
          break;
        }
        left -= n, at += n;
        p->done += n;
      }
      close(outfd);
      if (bad || p->cancel) {
        fs::remove(dest, ec);  // (not a file cut short)
        break;
      }
    }
    close(in);
    if (bad) break;
    if (p->cancel) {
      fail("Stopped. The game isn't installed yet.");
      break;
    }
    ok = true;
  } while (false);
  if (ok) {
    std::lock_guard l(p->m);
    p->ok = true;
    p->result.clear();
  }
  p->running = false;
  p->finished = true;
}

}  // namespace softdrink::hub::install
