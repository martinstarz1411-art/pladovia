// Pladovia - libretro host. SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <atomic>
#include <cstdint>
#include <deque>
#include <map>
#include <mutex>
#include <string>
#include <vector>
#include "hw.h"
#include "libretro.h"

namespace lume {

struct Option {
    std::string key, desc;
    std::vector<std::string> values;
};

struct MemMap {
    uint64_t start, len;
    uint8_t *ptr;
};

/** Ring buffer between the emulation thread (writer) and the audio callback (reader). */
class AudioRing {
public:
    static constexpr size_t kFrames = 1 << 14;  // stereo frames, power of two
    void push(const int16_t *lr, size_t n);
    /** Fill `out` with n stereo frames at outRate, resampled from inRate with gentle drift control. */
    void pull(int16_t *out, size_t n, double inRate, double outRate, float volume);
    void clear();
    size_t fill() const { return size_t(w_.load(std::memory_order_acquire) - r_.load(std::memory_order_acquire)); }
    std::atomic<int> target{2400};  // wanted fill level in input frames
    std::atomic<long> underruns{0};
private:
    int16_t buf_[kFrames * 2] = {};
    std::atomic<uint64_t> w_{0}, r_{0};
    std::atomic<bool> flush_{false};
    double frac_ = 0;
    float gain_ = 0;
    bool primed_ = false;
};

/** One loaded libretro core with at most one game. Slot 0 is on the screen, slot 1 can hold a second, silent game (other library file). */
class Core {
public:
    static constexpr int kSlots = 2;
    explicit Core(int slot = 0) : slot_(slot) {}
    static Core *current(int slot = 0);
    bool open(const std::string &lib, const std::string &sysDir, const std::string &saveDir,
              const std::map<std::string, std::string> &opts, int language, std::string &err);
    bool load(const std::string &path, std::string &err, int fd = -1);
    void close();
    void run();
    void reset() { retro_reset_(); }

    std::vector<uint8_t> serialize();
    bool unserialize(const uint8_t *d, size_t n);
    size_t stateSize() { return retro_serialize_size_ ? retro_serialize_size_() : 0; }

    uint8_t *memory(unsigned id) { return static_cast<uint8_t *>(retro_get_memory_data_(id)); }
    size_t memorySize(unsigned id) { return retro_get_memory_size_(id); }
    uint8_t *busPtr(uint64_t addr, uint64_t n);

    void cheatReset() { retro_cheat_reset_(); }
    void cheatSet(unsigned i, bool on, const char *code) { retro_cheat_set_(i, on, code); }

    std::string option(const std::string &key);
    void setOption(const std::string &key, const std::string &v);

    double fps() const { double f = av.timing.fps; return f > 1 && f < 500 ? f : 60.0; }
    double sampleRate() const { double r = av.timing.sample_rate; return r > 1000 && r < 400000 ? r : 44100; }

    // set by the frontend before run()
    uint32_t joypad = 0;
    int16_t px = 0, py = 0;
    bool pdown = false;
    bool wantVideo = true, wantAudio = true;

    // results
    std::string name, version;
    std::vector<Option> options;
    std::map<std::string, std::string> values;
    std::vector<std::string> messages;
    std::vector<MemMap> maps;
    retro_system_av_info av{};
    retro_pixel_format pixfmt = RETRO_PIXEL_FORMAT_0RGB1555;
    std::vector<uint8_t> frame;   // tightly packed, native pixel format
    /** the picture in main memory; for cores that draw with the graphics chip it is fetched now */
    std::vector<uint8_t> &pixels() { if (hw.active && frame.empty()) hw.read(frame); return frame; }
    unsigned fw = 0, fh = 0, bpp = 2;
    uint64_t frameSerial = 0;
    int mapSerial = 0;            // counts changes of maps (some cores report them with the first frame)
    uint64_t audioFrames = 0;     // produced since start (used to measure the real frame rate)
    AudioRing ring;
    Hw hw;                        // only used by cores that draw with the graphics chip
    bool loaded = false;

    // rewind: newest state in full + chain of xor deltas
    bool rewindPush();
    bool rewindPop();
    void rewindClear();
    size_t rewindCount() const { return deltas_.size(); }
    size_t rewindBudget = 96u << 20;

    // libretro callbacks
    bool env(unsigned cmd, void *data);
    void video(const void *data, unsigned w, unsigned h, size_t pitch);
    size_t audio(const int16_t *d, size_t n);
    int16_t input(unsigned port, unsigned dev, unsigned idx, unsigned id);

private:
    int slot_;
    void *so_ = nullptr;
    bool inited_ = false, dirty_ = false;
    std::string sys_, save_, lib_, path_;
    std::map<std::string, std::string> handed_;
    std::deque<std::string> kept_;
    std::vector<uint8_t> rom_;
    void *romMap_ = nullptr;
    size_t romLen_ = 0;
    int lang_ = 0;
    std::vector<uint8_t> last_;
    std::deque<std::vector<uint8_t>> deltas_;
    size_t deltaBytes_ = 0;

#define F(ret, fn, ...) ret (*fn##_)(__VA_ARGS__) = nullptr;
    F(unsigned, retro_api_version)
    F(void, retro_init) F(void, retro_deinit)
    F(void, retro_get_system_info, retro_system_info *)
    F(void, retro_get_system_av_info, retro_system_av_info *)
    F(void, retro_set_environment, retro_environment_t)
    F(void, retro_set_video_refresh, retro_video_refresh_t)
    F(void, retro_set_audio_sample, retro_audio_sample_t)
    F(void, retro_set_audio_sample_batch, retro_audio_sample_batch_t)
    F(void, retro_set_input_poll, retro_input_poll_t)
    F(void, retro_set_input_state, retro_input_state_t)
    F(void, retro_set_controller_port_device, unsigned, unsigned)
    F(void, retro_reset) F(void, retro_run)
    F(size_t, retro_serialize_size)
    F(bool, retro_serialize, void *, size_t)
    F(bool, retro_unserialize, const void *, size_t)
    F(void, retro_cheat_reset)
    F(void, retro_cheat_set, unsigned, bool, const char *)
    F(bool, retro_load_game, const retro_game_info *)
    F(void, retro_unload_game)
    F(void *, retro_get_memory_data, unsigned)
    F(size_t, retro_get_memory_size, unsigned)
#undef F
};

void logLine(const char *fmt, ...);

}  // namespace lume
