// SOFTDRINK 2K28 PS5 - the hub's Install page, underneath: finds Xbox disc images (the ISO that 2K5 Mod Studio
// builds), reads their file lists and copies the game out of one into the app's GameData folder. The ISO itself is
// only ever read.
//
// Plain C++ (std::filesystem + POSIX reads): it also runs on a PC, for tests.
#pragma once

#include <atomic>
#include <cstdint>
#include <filesystem>
#include <mutex>
#include <string>
#include <vector>

namespace softdrink::hub::install {

namespace fs = std::filesystem;

// A file inside a disc image.
struct IsoFile {
  std::string path;     // in the game folder, with forward slashes
  uint64_t offset = 0;  // in the image file
  uint32_t size = 0;
};

// A disc image, with its list of files read.
struct Iso {
  fs::path file;
  uint64_t bytes = 0;           // the image file's size
  std::vector<IsoFile> files;   // default.xbe last
  uint64_t total = 0;           // of the files
  bool has_xbe = false;         // default.xbe is in it
  bool xbe_ok = false;          // ...and is the game program this app was made from
  std::string where;            // "USB drive", "This PS5": for the list
};

// Whether `file` is an Xbox disc image (an XISO, or a full dump with the video partition in front), and what is in
// it. Reads the directory and default.xbe; nothing is written.
bool OpenIso(const fs::path& file, Iso* out);

// Every disc image in `places` (each folder and the folders in it), the ones for this app first.
std::vector<Iso> FindIsos(const std::vector<fs::path>& places);

// What the game folder has.
struct State {
  bool xbe = false;     // default.xbe is there
  bool xbe_ok = false;  // ...and is the one this app was made from
  uint32_t files = 0;
  uint64_t bytes = 0;
  bool Installed() const { return xbe; }
};
State Look(const fs::path& game);

// A job's progress, shared with the hub (atomics, and the strings under `m`).
struct Progress {
  std::atomic<uint64_t> done{0}, total{0};  // bytes
  std::atomic<uint32_t> file_no{0}, file_count{0};
  std::atomic<bool> cancel{false}, running{false}, finished{false};
  std::mutex m;
  std::string file;  // being copied
  // when finished
  bool ok = false;
  std::string result;  // what went wrong, for the player
  void SetFile(std::string f) {
    std::lock_guard l(m);
    file = std::move(f);
  }
  std::string File() {
    std::lock_guard l(m);
    return file;
  }
};

// Copies every file of `iso` into `game`, default.xbe last, so a copy that stopped half way is never taken for an
// installed game. Blocks until done, cancelled or failed: run it on a thread of its own.
void Install(const Iso& iso, const fs::path& game, Progress* p);

// A folder's entries (none if it can't be read; never throws).
std::vector<fs::directory_entry> ListDir(const fs::path& dir);

// "6.6 GB" etc. for messages.
std::string Bytes(uint64_t n);

// Copies a folder's contents (recursively) into another. False on any error.
bool CopyInto(const fs::path& from, const fs::path& to);

// A folder's files: total size and count.
uint64_t FolderBytes(const fs::path& dir, uint32_t* files = nullptr);

}  // namespace softdrink::hub::install
