// Pladovia - libretro host. SPDX-License-Identifier: GPL-3.0-or-later
#include "core.h"

#include <android/log.h>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace lume {

static Core *g[Core::kSlots] = {};

void logLine(const char *fmt, ...) {
    va_list a;
    va_start(a, fmt);
    __android_log_vprint(ANDROID_LOG_INFO, "Pladovia", fmt, a);
    va_end(a);
}

// ---------------------------------------------------------------- audio ring
void AudioRing::push(const int16_t *lr, size_t n) {
    uint64_t w = w_.load(std::memory_order_relaxed), r = r_.load(std::memory_order_acquire);
    size_t room = kFrames - size_t(w - r);
    if (n > room) n = room;  // full: drop the newest samples (fast-forward, stalled output)
    for (size_t i = 0; i < n; i++) {
        size_t k = (w + i) & (kFrames - 1);
        buf_[k * 2] = lr[i * 2];
        buf_[k * 2 + 1] = lr[i * 2 + 1];
    }
    w_.store(w + n, std::memory_order_release);
}

void AudioRing::clear() { flush_.store(true); }

void AudioRing::pull(int16_t *out, size_t n, double inRate, double outRate, float volume) {
    uint64_t w = w_.load(std::memory_order_acquire), r = r_.load(std::memory_order_relaxed);
    if (flush_.exchange(false)) {
        r = w;
        primed_ = false;
    }
    int tgt = target.load(std::memory_order_relaxed);
    double have = double(w - r);
    if (!primed_ && have >= tgt) primed_ = true;
    // drift control: play up to 3 % faster/slower so the fill level stays at the target
    double err = (have - tgt) / tgt;
    double adj = 1.0 + 0.03 * std::fmax(-1.0, std::fmin(1.0, err));
    double step = inRate / outRate * adj;
    for (size_t i = 0; i < n; i++) {
        bool ok = primed_ && (w - r) >= 2;
        float want = ok ? volume : 0.0f;
        gain_ += (want - gain_) * 0.01f;
        if (!ok) {
            if (primed_) {
                primed_ = false;
                underruns.fetch_add(1);
            }
            out[i * 2] = out[i * 2 + 1] = 0;
            gain_ = 0;
            continue;
        }
        size_t a = r & (kFrames - 1), b = (r + 1) & (kFrames - 1);
        for (int c = 0; c < 2; c++) {
            double s = buf_[a * 2 + c] + (buf_[b * 2 + c] - buf_[a * 2 + c]) * frac_;
            out[i * 2 + c] = int16_t(s * gain_);
        }
        frac_ += step;
        auto whole = uint64_t(frac_);
        frac_ -= double(whole);
        r += whole;
        if (r > w) r = w;
    }
    r_.store(r, std::memory_order_release);
}

// ---------------------------------------------------------------- C trampolines
template <int N> struct Cb {
    static bool env(unsigned c, void *d) { return g[N] && g[N]->env(c, d); }
    static void video(const void *d, unsigned w, unsigned h, size_t p) { if (g[N]) g[N]->video(d, w, h, p); }
    static void sample(int16_t l, int16_t r) { int16_t v[2] = {l, r}; if (g[N]) g[N]->audio(v, 1); }
    static size_t batch(const int16_t *d, size_t n) { return g[N] ? g[N]->audio(d, n) : n; }
    static void poll() {}
    static int16_t state(unsigned p, unsigned d, unsigned i, unsigned id) { return g[N] ? g[N]->input(p, d, i, id) : 0; }
};
static void cbLog(enum retro_log_level lvl, const char *fmt, ...) {
    if (lvl < RETRO_LOG_WARN) return;
    va_list a;
    va_start(a, fmt);
    __android_log_vprint(ANDROID_LOG_WARN, "PladoviaCore", fmt, a);
    va_end(a);
}

Core *Core::current(int slot) { return g[slot]; }

bool Core::open(const std::string &lib, const std::string &sysDir, const std::string &saveDir,
                const std::map<std::string, std::string> &opts, int language, std::string &err) {
    if (g[slot_]) { err = "core already open"; return false; }
    lib_ = lib; sys_ = sysDir; save_ = saveDir; values = opts; lang_ = language;
    so_ = dlopen(lib.c_str(), RTLD_NOW | RTLD_LOCAL);
    if (!so_) { err = dlerror(); return false; }
#define S(fn) fn##_ = reinterpret_cast<decltype(fn##_)>(dlsym(so_, #fn)); if (!fn##_) { err = "missing " #fn; dlclose(so_); so_ = nullptr; return false; }
    S(retro_api_version) S(retro_init) S(retro_deinit) S(retro_get_system_info) S(retro_get_system_av_info)
    S(retro_set_environment) S(retro_set_video_refresh) S(retro_set_audio_sample) S(retro_set_audio_sample_batch)
    S(retro_set_input_poll) S(retro_set_input_state) S(retro_set_controller_port_device) S(retro_reset) S(retro_run)
    S(retro_serialize_size) S(retro_serialize) S(retro_unserialize) S(retro_cheat_reset) S(retro_cheat_set)
    S(retro_load_game) S(retro_unload_game) S(retro_get_memory_data) S(retro_get_memory_size)
#undef S
    g[slot_] = this;
    retro_system_info si{};
    retro_get_system_info_(&si);
    name = si.library_name ? si.library_name : "?";
    version = si.library_version ? si.library_version : "";
    bool z = slot_ == 0;
    retro_set_environment_(z ? Cb<0>::env : Cb<1>::env);
    retro_init_();
    inited_ = true;
    retro_set_video_refresh_(z ? Cb<0>::video : Cb<1>::video);
    retro_set_audio_sample_(z ? Cb<0>::sample : Cb<1>::sample);
    retro_set_audio_sample_batch_(z ? Cb<0>::batch : Cb<1>::batch);
    retro_set_input_poll_(z ? Cb<0>::poll : Cb<1>::poll);
    retro_set_input_state_(z ? Cb<0>::state : Cb<1>::state);
    return true;
}

bool Core::load(const std::string &path, std::string &err, int fd) {
    path_ = path;
    retro_system_info si{};
    retro_get_system_info_(&si);
    retro_game_info gi{};
    gi.path = path_.c_str();
    bool own = fd < 0;
    if (!si.need_fullpath) {
        if (own) fd = ::open(path.c_str(), O_RDONLY | O_CLOEXEC);
        struct stat st{};
        if (fd < 0 || fstat(fd, &st) || st.st_size <= 0) {
            if (own && fd >= 0) ::close(fd);
            err = "cannot read file";
            return false;
        }
        romLen_ = size_t(st.st_size);
        // private writable mapping: pages are only loaded when needed, the file itself never changes
        void *m = mmap(nullptr, romLen_, PROT_READ | PROT_WRITE, MAP_PRIVATE, fd, 0);
        if (m != MAP_FAILED) romMap_ = m;
        else {
            rom_.resize(romLen_);
            size_t o = 0;
            while (o < romLen_) {
                ssize_t n = pread(fd, rom_.data() + o, romLen_ - o, off_t(o));
                if (n <= 0) break;
                o += size_t(n);
            }
            if (o != romLen_) { if (own) ::close(fd); err = "cannot read file"; return false; }
        }
        if (own) ::close(fd);
        gi.data = romMap_ ? romMap_ : rom_.data();
        gi.size = romLen_;
    }
    // cores that read the file themselves get its real place (the descriptor may belong to a picked document)
    if (si.need_fullpath && fd >= 0) {
        char link[64], real[1024];
        snprintf(link, sizeof link, "/proc/self/fd/%d", fd);
        ssize_t n = readlink(link, real, sizeof real - 1);
        if (n > 0) { real[n] = 0; if (access(real, R_OK) == 0) { path_ = real; gi.path = path_.c_str(); } }
    }
    if (!retro_load_game_(&gi)) { err = "the core rejected this file"; return false; }
    loaded = true;
    // large games are copied by the core: drop our pages, they would be read again from the file when needed
    if (romMap_ && romLen_ > (40u << 20)) madvise(romMap_, romLen_, MADV_DONTNEED);
    if (hw.active && hw.cb.context_reset) hw.cb.context_reset();
    retro_get_system_av_info_(&av);
    retro_set_controller_port_device_(0, RETRO_DEVICE_JOYPAD);
    return true;
}

void Core::close() {
    if (loaded && hw.active && hw.cb.context_destroy) hw.cb.context_destroy();
    if (loaded) retro_unload_game_();
    loaded = false;
    if (inited_) retro_deinit_();
    inited_ = false;
    // cores that draw with the graphics chip keep threads of their own: their library must stay loaded
    bool keep = hw.active;
    hw.destroy();
    if (so_ && !keep) dlclose(so_);
    so_ = nullptr;
    rewindClear();
    rom_.clear();
    rom_.shrink_to_fit();
    if (romMap_) munmap(romMap_, romLen_);
    romMap_ = nullptr;
    if (g[slot_] == this) g[slot_] = nullptr;
}

void Core::run() { hw.bind(); retro_run_(); }

std::vector<uint8_t> Core::serialize() {
    std::vector<uint8_t> b(retro_serialize_size_());
    if (b.empty() || !retro_serialize_(b.data(), b.size())) b.clear();
    return b;
}

bool Core::unserialize(const uint8_t *d, size_t n) { return retro_unserialize_(d, n); }

uint8_t *Core::busPtr(uint64_t addr, uint64_t n) {
    for (auto &m : maps)
        if (m.start <= addr && addr + n <= m.start + m.len) return m.ptr + (addr - m.start);
    return nullptr;
}

std::string Core::option(const std::string &key) {
    const Option *o = nullptr;
    for (auto &x : options) if (x.key == key) { o = &x; break; }
    auto it = values.find(key);
    if (it != values.end()) {
        if (!o || o->values.empty()) return it->second;
        for (auto &v : o->values) if (v == it->second) return v;
    }
    return o && !o->values.empty() ? o->values[0] : "";
}

void Core::setOption(const std::string &key, const std::string &v) { values[key] = v; dirty_ = true; }

// ---------------------------------------------------------------- environment
bool Core::env(unsigned cmd, void *data) {
    switch (cmd & 0xFFFF) {
        case RETRO_ENVIRONMENT_GET_CAN_DUPE: *static_cast<bool *>(data) = true; return true;
        case RETRO_ENVIRONMENT_SET_MESSAGE: {
            auto *m = static_cast<retro_message *>(data);
            if (m->msg) messages.emplace_back(m->msg);
            return true;
        }
        case RETRO_ENVIRONMENT_SET_MESSAGE_EXT: {
            auto *m = static_cast<retro_message_ext *>(data);
            if (m->msg && m->target != RETRO_MESSAGE_TARGET_LOG) messages.emplace_back(m->msg);
            return true;
        }
        case RETRO_ENVIRONMENT_GET_MESSAGE_INTERFACE_VERSION: *static_cast<unsigned *>(data) = 1; return true;
        case RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL: return true;
        case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
        case RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY: *static_cast<const char **>(data) = sys_.c_str(); return true;
        case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY: *static_cast<const char **>(data) = save_.c_str(); return true;
        case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: pixfmt = *static_cast<retro_pixel_format *>(data); return pixfmt <= RETRO_PIXEL_FORMAT_RGB565;
        case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS: return true;
        case RETRO_ENVIRONMENT_SET_MEMORY_MAPS & 0xFFFF: {
            auto *mm = static_cast<const retro_memory_map *>(data);
            maps.clear();
            mapSerial++;
            for (unsigned i = 0; i < mm->num_descriptors && i < 256; i++) {
                auto &d = mm->descriptors[i];
                if (d.ptr && d.len) maps.push_back({d.start, d.len, static_cast<uint8_t *>(d.ptr) + d.offset});
            }
            return true;
        }
        case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO:
        case RETRO_ENVIRONMENT_SET_SERIALIZATION_QUIRKS & 0xFFFF:
        case RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME:
        case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_DISPLAY:
        case RETRO_ENVIRONMENT_SET_CONTENT_INFO_OVERRIDE:
        case RETRO_ENVIRONMENT_SET_MINIMUM_AUDIO_LATENCY:
        case 78: return cmd != RETRO_ENVIRONMENT_SET_CONTENT_INFO_OVERRIDE;
        case RETRO_ENVIRONMENT_GET_VARIABLE: {
            auto *v = static_cast<retro_variable *>(data);
            if (!v->key) return false;
            std::string val = option(v->key);
            if (val.empty()) return false;
            auto it = handed_.find(v->key);
            if (it == handed_.end() || it->second != val) {
                kept_.push_back(val);  // the core may keep the pointer: never free it
                handed_[v->key] = val;
            }
            for (auto r = kept_.rbegin(); r != kept_.rend(); ++r) if (*r == val) { v->value = r->c_str(); break; }
            return true;
        }
        case RETRO_ENVIRONMENT_SET_VARIABLES: {
            options.clear();
            for (auto *v = static_cast<const retro_variable *>(data); v && v->key; v++) {
                Option o;
                o.key = v->key;
                std::string raw = v->value ? v->value : "";
                size_t p = raw.find(';');
                o.desc = raw.substr(0, p);
                std::string vals = p == std::string::npos ? "" : raw.substr(p + 1);
                size_t s = vals.find_first_not_of(' ');
                vals = s == std::string::npos ? "" : vals.substr(s);
                size_t a = 0;
                while (a <= vals.size()) {
                    size_t b = vals.find('|', a);
                    if (b == std::string::npos) b = vals.size();
                    if (b > a) o.values.push_back(vals.substr(a, b - a));
                    a = b + 1;
                }
                options.push_back(std::move(o));
            }
            return true;
        }
        case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE: *static_cast<bool *>(data) = dirty_; dirty_ = false; return true;
        case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION: *static_cast<unsigned *>(data) = 0; return true;
        case RETRO_ENVIRONMENT_GET_LIBRETRO_PATH: *static_cast<const char **>(data) = lib_.c_str(); return true;
        case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: static_cast<retro_log_callback *>(data)->log = cbLog; return true;
        case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO: av = *static_cast<retro_system_av_info *>(data); return true;
        case RETRO_ENVIRONMENT_SET_GEOMETRY: av.geometry = *static_cast<retro_game_geometry *>(data); return true;
        case RETRO_ENVIRONMENT_GET_USERNAME: *static_cast<const char **>(data) = "Player"; return true;
        case RETRO_ENVIRONMENT_GET_LANGUAGE: *static_cast<unsigned *>(data) = unsigned(lang_); return true;
        case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE & 0xFFFF: *static_cast<int *>(data) = 3; return true;
        case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS & 0xFFFF: return true;
        case RETRO_ENVIRONMENT_SET_VARIABLE: {
            auto *v = static_cast<const retro_variable *>(data);
            if (v && v->key && v->value) setOption(v->key, v->value);
            return true;
        }
        case RETRO_ENVIRONMENT_GET_PREFERRED_HW_RENDER: *static_cast<unsigned *>(data) = RETRO_HW_CONTEXT_OPENGLES3; return true;
        case RETRO_ENVIRONMENT_SET_HW_RENDER & 0xFFFF: {
            auto *r = static_cast<retro_hw_render_callback *>(data);
            if (slot_ || (r->context_type != RETRO_HW_CONTEXT_OPENGLES3 && r->context_type != RETRO_HW_CONTEXT_OPENGLES_VERSION && r->context_type != RETRO_HW_CONTEXT_OPENGLES2)) return false;
            r->get_current_framebuffer = [] { return uintptr_t(g[0] ? g[0]->hw.fbo() : 0); };
            r->get_proc_address = [](const char *s) { return reinterpret_cast<retro_proc_address_t>(eglGetProcAddress(s)); };
            hw.cb = *r;
            return hw.active || hw.create();
        }
        default: return false;
    }
}

void Core::video(const void *data, unsigned w, unsigned h, size_t pitch) {
    if (!data || !wantVideo) return;
    if (data == RETRO_HW_FRAME_BUFFER_VALID) {
        bpp = 4;
        if (hw.active && hw.take(w, h)) { fw = w; fh = h; frameSerial++; frame.clear(); }
        return;
    }
    bpp = pixfmt == RETRO_PIXEL_FORMAT_XRGB8888 ? 4 : 2;
    size_t row = size_t(w) * bpp;
    frame.resize(row * h);
    auto *s = static_cast<const uint8_t *>(data);
    if (pitch == row) memcpy(frame.data(), s, row * h);
    else for (unsigned y = 0; y < h; y++) memcpy(&frame[y * row], s + y * pitch, row);
    fw = w; fh = h;
    frameSerial++;
}

size_t Core::audio(const int16_t *d, size_t n) {
    audioFrames += n;
    if (wantAudio) ring.push(d, n);
    return n;
}

int16_t Core::input(unsigned port, unsigned dev, unsigned idx, unsigned id) {
    if (port) return 0;
    dev &= RETRO_DEVICE_MASK;
    if (dev == RETRO_DEVICE_JOYPAD)
        return id == RETRO_DEVICE_ID_JOYPAD_MASK ? int16_t(joypad & 0x7FFF) : int16_t((joypad >> id) & 1);
    if (dev == RETRO_DEVICE_POINTER && idx == 0) switch (id) {
        case RETRO_DEVICE_ID_POINTER_X: return px;
        case RETRO_DEVICE_ID_POINTER_Y: return py;
        case RETRO_DEVICE_ID_POINTER_PRESSED:
        case RETRO_DEVICE_ID_POINTER_COUNT: return pdown;
        default: break;
    }
    // systems with a round pad: the direction buttons move it as well
    if (dev == RETRO_DEVICE_ANALOG && hw.active && idx == RETRO_DEVICE_INDEX_ANALOG_LEFT) {
        auto b = [&](unsigned i) { return int(joypad >> i & 1); };
        int x = b(RETRO_DEVICE_ID_JOYPAD_RIGHT) - b(RETRO_DEVICE_ID_JOYPAD_LEFT), y = b(RETRO_DEVICE_ID_JOYPAD_DOWN) - b(RETRO_DEVICE_ID_JOYPAD_UP);
        int full = x && y ? 23170 : 32767;
        return int16_t((id == RETRO_DEVICE_ID_ANALOG_X ? x : y) * full);
    }
    return 0;
}

// ---------------------------------------------------------------- rewind
// delta = sequence of (zero words u32, literal words u32, literal data) over the xor of two states
static void pack(const std::vector<uint8_t> &a, const std::vector<uint8_t> &b, std::vector<uint8_t> &out) {
    size_t n = a.size() / 8;
    auto *x = reinterpret_cast<const uint64_t *>(a.data()), *y = reinterpret_cast<const uint64_t *>(b.data());
    auto put = [&](const void *p, size_t k) {
        size_t o = out.size();
        out.resize(o + k);
        memcpy(&out[o], p, k);
    };
    size_t i = 0;
    std::vector<uint64_t> lit;
    while (i < n) {
        size_t s = i;
        while (i < n && x[i] == y[i]) i++;
        uint32_t zero = uint32_t(i - s);
        lit.clear();
        while (i < n && (x[i] != y[i] || (i + 1 < n && x[i + 1] != y[i + 1]))) { lit.push_back(x[i] ^ y[i]); i++; }
        uint32_t h[2] = {zero, uint32_t(lit.size())};
        put(h, 8);
        if (!lit.empty()) put(lit.data(), lit.size() * 8);
    }
    for (size_t k = n * 8; k < a.size(); k++) { uint8_t c = a[k] ^ b[k]; put(&c, 1); }
}

static void unpack(std::vector<uint8_t> &s, const std::vector<uint8_t> &d) {
    size_t n = s.size() / 8, i = 0, p = 0;
    auto *x = reinterpret_cast<uint64_t *>(s.data());
    while (i < n) {
        uint32_t h[2];
        memcpy(h, &d[p], 8);
        p += 8;
        i += h[0];
        for (uint32_t k = 0; k < h[1]; k++, i++, p += 8) { uint64_t v; memcpy(&v, &d[p], 8); x[i] ^= v; }
    }
    for (size_t k = n * 8; k < s.size(); k++) s[k] ^= d[p++];
}

bool Core::rewindPush() {
    auto st = serialize();
    if (st.empty()) return false;
    if (last_.size() == st.size()) {
        std::vector<uint8_t> d;
        pack(last_, st, d);
        d.shrink_to_fit();
        deltaBytes_ += d.size();
        deltas_.push_back(std::move(d));
        while (deltaBytes_ > rewindBudget && !deltas_.empty()) {
            deltaBytes_ -= deltas_.front().size();
            deltas_.pop_front();
        }
    } else rewindClear();
    last_ = std::move(st);
    return true;
}

bool Core::rewindPop() {
    if (last_.empty()) return false;
    if (deltas_.empty()) { bool ok = unserialize(last_.data(), last_.size()); (void) ok; return false; }
    unpack(last_, deltas_.back());
    deltaBytes_ -= deltas_.back().size();
    deltas_.pop_back();
    return unserialize(last_.data(), last_.size());
}

void Core::rewindClear() { deltas_.clear(); deltaBytes_ = 0; last_.clear(); }

}  // namespace lume
