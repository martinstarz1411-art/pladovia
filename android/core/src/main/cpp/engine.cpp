// Pladovia - drawing (EGL/GLES2), sound (AAudio) and the Java interface. SPDX-License-Identifier: GPL-3.0-or-later
#include "core.h"

#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <condition_variable>
#include <deque>
#include <functional>
#include <mutex>
#include <thread>
#include <dirent.h>
#include <sched.h>
#include <sys/resource.h>
#include <aaudio/AAudio.h>
#include <android/native_window_jni.h>
#include <cmath>
#include <cstring>
#include <jni.h>
#include <memory>
#include <algorithm>
#include <cstdio>
#include <sched.h>
#include <unistd.h>
#include <vector>

using namespace lume;

static std::unique_ptr<Core> core;

// ---------------------------------------------------------------- sound
namespace {
struct Sound {
    AAudioStream *st = nullptr;
    std::atomic<bool> broken{false};
    std::atomic<float> volume{0.8f};
    std::atomic<double> inRate{44100};
    double outRate = 48000;

    static aaudio_data_callback_result_t cb(AAudioStream *, void *u, void *data, int32_t n) {
        auto *s = static_cast<Sound *>(u);
        auto *c = Core::current();
        if (c) c->ring.pull(static_cast<int16_t *>(data), size_t(n), s->inRate, s->outRate, s->volume);
        else memset(data, 0, size_t(n) * 4);
        return AAUDIO_CALLBACK_RESULT_CONTINUE;
    }
    static void onError(AAudioStream *, void *u, aaudio_result_t) { static_cast<Sound *>(u)->broken = true; }

    bool start() {
        stop();
        AAudioStreamBuilder *b = nullptr;
        if (AAudio_createStreamBuilder(&b) != AAUDIO_OK) return false;
        AAudioStreamBuilder_setFormat(b, AAUDIO_FORMAT_PCM_I16);
        AAudioStreamBuilder_setChannelCount(b, 2);
        AAudioStreamBuilder_setPerformanceMode(b, AAUDIO_PERFORMANCE_MODE_LOW_LATENCY);
        AAudioStreamBuilder_setSharingMode(b, AAUDIO_SHARING_MODE_SHARED);
        AAudioStreamBuilder_setDataCallback(b, cb, this);
        AAudioStreamBuilder_setErrorCallback(b, onError, this);
        if (__builtin_available(android 28, *)) {
            AAudioStreamBuilder_setUsage(b, AAUDIO_USAGE_GAME);
            AAudioStreamBuilder_setContentType(b, AAUDIO_CONTENT_TYPE_SONIFICATION);
        }
        aaudio_result_t r = AAudioStreamBuilder_openStream(b, &st);
        AAudioStreamBuilder_delete(b);
        if (r != AAUDIO_OK) { st = nullptr; return false; }
        outRate = AAudioStream_getSampleRate(st);
        AAudioStream_setBufferSizeInFrames(st, AAudioStream_getFramesPerBurst(st) * 3);
        broken = false;
        return AAudioStream_requestStart(st) == AAUDIO_OK;
    }
    void stop() {
        if (!st) return;
        AAudioStream_requestStop(st);
        AAudioStream_close(st);
        st = nullptr;
    }
} snd;

// ---------------------------------------------------------------- drawing
const char *VS = "attribute vec4 a; varying highp vec2 v; void main(){ gl_Position=vec4(a.xy,0.,1.); v=a.zw; }";
const char *FS = R"(
precision highp float;
varying highp vec2 v;
uniform sampler2D t;
uniform vec2 ts;      // texture size in texels
uniform vec2 sc;      // screen pixels per texel
uniform float mode;   // 0 sharp, 1 soft, 2 lcd
uniform float swz;    // 1: texture holds B,G,R,x bytes
uniform vec4 lim;     // texel limits of this part
uniform float alpha;
void main(){
  vec2 p = v * ts;
  vec2 q = p;
  if (mode < 0.5 || mode > 1.5) {
    vec2 f = fract(p) - 0.5;
    vec2 r = 0.5 - 0.5 / max(sc, vec2(1.0));
    q = floor(p) + 0.5 + sign(f) * max(abs(f) - r, 0.0) * max(sc, vec2(1.0));
  }
  q = clamp(q, lim.xy + 0.5, lim.zw - 0.5);
  vec3 c = texture2D(t, q / ts).rgb;
  if (swz > 0.5) c = c.bgr;
  if (mode > 1.5) {
    vec2 g = fract(p);
    vec2 w = clamp(1.0 / max(sc, vec2(1.0)), 0.0, 0.5);
    float line = max(step(1.0 - w.x, g.x), step(1.0 - w.y, g.y));
    c = c * 1.06 * (1.0 - 0.32 * line);
  }
  gl_FragColor = vec4(c, alpha);
})";

// a finished picture of the core together with its place on the screen
struct Pic {
    std::vector<uint8_t> frame;
    unsigned fw = 0, fh = 0, bpp = 0;
    int pixfmt = 0;
    uint64_t frameSerial = 0;
    float q[9 * 8];
    int n = 0, mode = 0, rgb = 0;
    GLuint tex = 0;             // picture that is already on the graphics chip
    GLsync ready = nullptr;
};

struct Gfx {
    EGLDisplay dpy = EGL_NO_DISPLAY;
    EGLContext ctx = EGL_NO_CONTEXT;
    EGLSurface surf = EGL_NO_SURFACE, pbuf = EGL_NO_SURFACE;
    EGLConfig cfg = nullptr;
    ANativeWindow *win = nullptr;
    GLuint prog = 0, tex = 0;
    GLint uTs, uSc, uMode, uSwz, uLim, uAlpha;
    unsigned tw = 0, th = 0, tb = 0;
    uint64_t serial = 0;
    bool haveFrame = false;
    GLuint shown = 0;

    static GLuint shader(GLenum t, const char *s) {
        GLuint h = glCreateShader(t);
        glShaderSource(h, 1, &s, nullptr);
        glCompileShader(h);
        GLint ok = 0;
        glGetShaderiv(h, GL_COMPILE_STATUS, &ok);
        if (!ok) { char b[512]; glGetShaderInfoLog(h, 512, nullptr, b); logLine("shader: %s", b); }
        return h;
    }

    bool init() {
        if (ctx != EGL_NO_CONTEXT) return true;
        dpy = eglGetDisplay(EGL_DEFAULT_DISPLAY);
        eglInitialize(dpy, nullptr, nullptr);
        const EGLint ca[] = {EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT, EGL_SURFACE_TYPE, EGL_WINDOW_BIT | EGL_PBUFFER_BIT,
                             EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_NONE};
        EGLint n = 0;
        if (!eglChooseConfig(dpy, ca, &cfg, 1, &n) || n < 1) return false;
        const EGLint xa[] = {EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE};
        ctx = eglCreateContext(dpy, cfg, EGL_NO_CONTEXT, xa);
        const EGLint pa[] = {EGL_WIDTH, 1, EGL_HEIGHT, 1, EGL_NONE};
        pbuf = eglCreatePbufferSurface(dpy, cfg, pa);
        eglMakeCurrent(dpy, pbuf, pbuf, ctx);
        Hw::share = ctx;
        prog = glCreateProgram();
        glAttachShader(prog, shader(GL_VERTEX_SHADER, VS));
        glAttachShader(prog, shader(GL_FRAGMENT_SHADER, FS));
        glBindAttribLocation(prog, 0, "a");
        glLinkProgram(prog);
        uTs = glGetUniformLocation(prog, "ts"); uSc = glGetUniformLocation(prog, "sc");
        uMode = glGetUniformLocation(prog, "mode"); uSwz = glGetUniformLocation(prog, "swz");
        uLim = glGetUniformLocation(prog, "lim"); uAlpha = glGetUniformLocation(prog, "alpha");
        glGenTextures(1, &tex);
        glBindTexture(GL_TEXTURE_2D, tex);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
        return true;
    }

    void window(ANativeWindow *w) {
        if (!init()) { if (w) ANativeWindow_release(w); return; }
        eglMakeCurrent(dpy, pbuf, pbuf, ctx);
        if (surf != EGL_NO_SURFACE) eglDestroySurface(dpy, surf);
        surf = EGL_NO_SURFACE;
        if (win) ANativeWindow_release(win);
        win = w;
        if (!win) return;
        surf = eglCreateWindowSurface(dpy, cfg, win, nullptr);
        if (surf != EGL_NO_SURFACE) { eglMakeCurrent(dpy, surf, surf, ctx); eglSwapInterval(dpy, 1); }
    }

    void upload(Pic &c) {
        if (c.tex) {
            if (c.ready) glWaitSync(c.ready, 0, GL_TIMEOUT_IGNORED);
            shown = c.tex; tw = c.fw; th = c.fh; tb = 0; serial = 0; haveFrame = true;
            return;
        }
        shown = tex;
        if (c.frame.empty() || c.frameSerial == serial) return;
        serial = c.frameSerial;
        glBindTexture(GL_TEXTURE_2D, tex);
        const void *px = c.frame.data();
        std::vector<uint16_t> conv;
        if (c.bpp == 2 && c.pixfmt == RETRO_PIXEL_FORMAT_0RGB1555) {
            conv.resize(size_t(c.fw) * c.fh);
            auto *s = reinterpret_cast<const uint16_t *>(px);
            for (size_t i = 0; i < conv.size(); i++) conv[i] = uint16_t((s[i] & 0x7FE0) << 1 | (s[i] & 31));
            px = conv.data();
        }
        GLenum f = c.bpp == 4 ? GL_RGBA : GL_RGB, ty = c.bpp == 4 ? GL_UNSIGNED_BYTE : GL_UNSIGNED_SHORT_5_6_5;
        if (tw != c.fw || th != c.fh || tb != c.bpp) {
            glTexImage2D(GL_TEXTURE_2D, 0, GLint(f), GLsizei(c.fw), GLsizei(c.fh), 0, f, ty, px);
            tw = c.fw; th = c.fh; tb = c.bpp;
        } else glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, GLsizei(tw), GLsizei(th), f, ty, px);
        haveFrame = true;
    }

    /** quads: 9 floats each - source x,y,w,h (0..1), target x,y,w,h (pixels), alpha */
    bool draw(Pic *c, const float *q, int n, int mode, float r, float g, float b) {
        if (surf == EGL_NO_SURFACE) return false;
        int W = ANativeWindow_getWidth(win), H = ANativeWindow_getHeight(win);
        glViewport(0, 0, W, H);
        glClearColor(r, g, b, 1);
        glClear(GL_COLOR_BUFFER_BIT);
        if (c) upload(*c);
        if (haveFrame && W > 0 && H > 0) {
            glUseProgram(prog);
            glBindTexture(GL_TEXTURE_2D, shown);
            glUniform2f(uTs, float(tw), float(th));
            glUniform1f(uMode, float(mode));
            glUniform1f(uSwz, tb == 4 ? 1.f : 0.f);
            for (int i = 0; i < n; i++, q += 9) {
                float x0 = q[4] / float(W) * 2 - 1, x1 = (q[4] + q[6]) / float(W) * 2 - 1;
                float y0 = 1 - q[5] / float(H) * 2, y1 = 1 - (q[5] + q[7]) / float(H) * 2;
                float v[16] = {x0, y0, q[0], q[1], x1, y0, q[0] + q[2], q[1], x0, y1, q[0], q[1] + q[3], x1, y1, q[0] + q[2], q[1] + q[3]};
                glUniform2f(uSc, q[6] / (q[2] * float(tw)), q[7] / (q[3] * float(th)));
                glUniform4f(uLim, q[0] * float(tw), q[1] * float(th), (q[0] + q[2]) * float(tw), (q[1] + q[3]) * float(th));
                glUniform1f(uAlpha, q[8]);
                if (q[8] < 1) { glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA); } else glDisable(GL_BLEND);
                glEnableVertexAttribArray(0);
                glVertexAttribPointer(0, 4, GL_FLOAT, GL_FALSE, 0, v);
                glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
            }
        }
        return eglSwapBuffers(dpy, surf) == EGL_TRUE;
    }

    void forget() { serial = 0; haveFrame = false; tw = th = tb = 0; }

    void destroy() {
        if (ctx == EGL_NO_CONTEXT) return;
        window(nullptr);
        eglMakeCurrent(dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        eglDestroySurface(dpy, pbuf);
        eglDestroyContext(dpy, ctx);
        ctx = Hw::share = EGL_NO_CONTEXT;
        prog = tex = 0;
        forget();
    }
};

std::atomic<int> drawThread{0};

/** Owns the drawing thread. depth 0: draw() returns after the picture was handed to the display (no added delay).
 *  depth n: up to n pictures wait in a queue, so single slow pictures of demanding scenes do not disturb the rhythm. */
class Output {
    Gfx gfx;
    std::thread th;
    std::mutex m;
    std::condition_variable work, done;
    std::deque<std::function<void()>> jobs;
    std::deque<std::unique_ptr<Pic>> pics;
    std::vector<std::unique_ptr<Pic>> spare;
    bool busy = false, quit = false, ok = true;

    void loop() {
        // the display thread may use every processor core
        drawThread = gettid();
        cpu_set_t s; CPU_ZERO(&s); for (int i = 0; i < 32; i++) CPU_SET(i, &s); sched_setaffinity(0, sizeof s, &s);
        setpriority(PRIO_PROCESS, 0, -8);
        std::unique_lock<std::mutex> l(m);
        for (;;) {
            work.wait(l, [&] { return quit || !jobs.empty() || !pics.empty(); });
            if (!pics.empty()) {
                auto p = std::move(pics.front()); pics.pop_front();
                busy = true; l.unlock();
                bool r = gfx.draw(p->fw ? p.get() : nullptr, p->q, p->n, p->mode, float(p->rgb >> 16 & 255) / 255, float(p->rgb >> 8 & 255) / 255, float(p->rgb & 255) / 255);
                l.lock(); busy = false; ok = r;
                spare.push_back(std::move(p));
            } else if (!jobs.empty()) {
                auto j = std::move(jobs.front()); jobs.pop_front();
                busy = true; l.unlock(); j(); l.lock(); busy = false;
            } else return;
            done.notify_all();
        }
    }
    void start() { if (!th.joinable()) { quit = false; th = std::thread([this] { loop(); }); } }
public:
    int depth = 0;
    /** runs on the drawing thread after all waiting pictures and returns when finished */
    void call(std::function<void(Gfx &)> f) {
        start();
        std::unique_lock<std::mutex> l(m);
        jobs.push_back([this, f] { f(gfx); });
        work.notify_one();
        done.wait(l, [&] { return jobs.empty() && pics.empty() && !busy; });
    }
    bool draw(Core *c, const float *q, int n, int mode, int rgb) {
        start();
        std::unique_ptr<Pic> p;
        { std::lock_guard<std::mutex> l(m); if (!spare.empty()) { p = std::move(spare.back()); spare.pop_back(); } }
        if (!p) p = std::make_unique<Pic>();
        p->tex = 0;
        if (c && c->hw.active) {
            p->tex = c->hw.picture(); p->ready = c->hw.ready(); p->frameSerial = 0;
            p->fw = p->tex ? c->fw : 0; p->fh = c->fh;
        } else if (c && !c->frame.empty()) {
            if (p->frameSerial != c->frameSerial) p->frame = c->frame;
            p->fw = c->fw; p->fh = c->fh; p->bpp = c->bpp; p->pixfmt = int(c->pixfmt); p->frameSerial = c->frameSerial;
        } else { p->fw = 0; p->frameSerial = 0; }
        std::copy(q, q + n * 9, p->q);
        p->n = n; p->mode = mode; p->rgb = rgb;
        std::unique_lock<std::mutex> l(m);
        pics.push_back(std::move(p));
        work.notify_one();
        size_t d = size_t(depth);
        done.wait(l, [&] { return d ? pics.size() < d : pics.empty() && !busy; });
        return ok;
    }
    void destroy() {
        if (!th.joinable()) return;
        call([](Gfx &g) { g.destroy(); });
        { std::lock_guard<std::mutex> l(m); quit = true; }
        work.notify_one();
        th.join();
        spare.clear(); depth = 0;
    }
} out;

std::string str(JNIEnv *e, jstring s) {
    if (!s) return "";
    jclass c = e->FindClass("java/lang/String");
    auto a = static_cast<jbyteArray>(e->CallObjectMethod(s, e->GetMethodID(c, "getBytes", "(Ljava/lang/String;)[B"), e->NewStringUTF("UTF-8")));
    jsize n = e->GetArrayLength(a);
    std::string r(size_t(n), 0);
    e->GetByteArrayRegion(a, 0, n, reinterpret_cast<jbyte *>(&r[0]));
    e->DeleteLocalRef(a);
    return r;
}

jstring jstr(JNIEnv *e, const std::string &s) {     // safe for any bytes a core may deliver
    std::string t;
    for (unsigned char c : s) t += c < 128 ? char(c) : '?';
    return e->NewStringUTF(t.c_str());
}

jbyteArray bytes(JNIEnv *e, const uint8_t *d, size_t n) {
    jbyteArray a = e->NewByteArray(jsize(n));
    if (a) e->SetByteArrayRegion(a, 0, jsize(n), reinterpret_cast<const jbyte *>(d));
    return a;
}
}  // namespace

#define J(ret, fn, ...) extern "C" JNIEXPORT ret JNICALL Java_app_pladovia_core_Native_##fn(JNIEnv *e, jclass, ##__VA_ARGS__)

J(jstring, open, jstring lib, jstring sys, jstring save, jobjectArray kv, jint lang) {
    std::map<std::string, std::string> o;
    for (jsize i = 0; i + 1 < e->GetArrayLength(kv); i += 2)
        o[str(e, jstring(e->GetObjectArrayElement(kv, i)))] = str(e, jstring(e->GetObjectArrayElement(kv, i + 1)));
    core = std::make_unique<Core>();
    out.call([](Gfx &g) { g.init(); });         // a core may want to share pictures with the drawing thread
    std::string err;
    if (core->open(str(e, lib), str(e, sys), str(e, save), o, lang, err)) return nullptr;
    core.reset();
    return jstr(e, err.empty() ? "?" : err);
}
J(jstring, load, jint fd, jstring name) {
    std::string err;
    if (core && core->load(str(e, name), err, fd)) { snd.inRate = core->sampleRate(); out.call([](Gfx &g) { g.forget(); }); return nullptr; }
    return jstr(e, err.empty() ? "?" : err);
}
J(void, close) { snd.stop(); if (core) core->close(); core.reset(); out.call([](Gfx &g) { g.forget(); }); }
J(void, reset) { if (core) core->reset(); }
J(void, run, jint joy, jint px, jint py, jboolean down, jboolean video, jboolean audio) {
    if (!core) return;
    core->joypad = uint32_t(joy); core->px = int16_t(px); core->py = int16_t(py); core->pdown = down;
    core->wantVideo = video; core->wantAudio = audio;
    core->run();
}
/** fps, sample rate, audio frames so far, frame w, frame h, sound underruns, ring fill, rewind entries, aspect ratio */
J(void, stats, jdoubleArray out) {
    if (!core) return;
    jdouble v[9] = {core->fps(), core->sampleRate(), double(core->audioFrames), double(core->fw), double(core->fh),
                    double(core->ring.underruns.load()), double(core->ring.fill()), double(core->rewindCount()), double(core->av.geometry.aspect_ratio)};
    e->SetDoubleArrayRegion(out, 0, 9, v);
}
J(jstring, coreName) { return jstr(e, core ? core->name + " " + core->version : ""); }
J(void, window, jobject surface) {
    ANativeWindow *w = surface ? ANativeWindow_fromSurface(e, surface) : nullptr;
    out.call([w](Gfx &g) { g.window(w); });
}
J(jboolean, draw, jfloatArray q, jint n, jint mode, jint rgb) {
    jfloat v[9 * 8];
    if (n > 8) n = 8;
    e->GetFloatArrayRegion(q, 0, n * 9, v);
    return out.draw(core.get(), v, n, mode, rgb);
}
J(void, destroyGfx) { out.destroy(); }
J(void, pictureQueue, jint n) { out.depth = n; }

J(jbyteArray, serialize) {
    if (!core) return nullptr;
    auto v = core->serialize();
    return v.empty() ? nullptr : bytes(e, v.data(), v.size());
}
J(jboolean, unserialize, jbyteArray d) {
    if (!core) return false;
    jsize n = e->GetArrayLength(d);
    std::vector<uint8_t> v(static_cast<size_t>(n));
    e->GetByteArrayRegion(d, 0, n, reinterpret_cast<jbyte *>(v.data()));
    return core->unserialize(v.data(), v.size());
}
J(jbyteArray, memory, jint id) {
    if (!core || !core->memory(unsigned(id))) return nullptr;
    return bytes(e, core->memory(unsigned(id)), core->memorySize(unsigned(id)));
}
J(jboolean, setMemory, jint id, jbyteArray d) {
    if (!core || !core->memory(unsigned(id))) return false;
    size_t n = std::min(core->memorySize(unsigned(id)), size_t(e->GetArrayLength(d)));
    e->GetByteArrayRegion(d, 0, jsize(n), reinterpret_cast<jbyte *>(core->memory(unsigned(id))));
    return n > 0;
}
/** quick check value of a memory area, so unchanged saves are not copied */
J(jlong, memoryHash, jint id) {
    if (!core || !core->memory(unsigned(id))) return 0;
    auto *p = core->memory(unsigned(id));
    size_t n = core->memorySize(unsigned(id));
    uint64_t h = 1469598103934665603ull ^ n;
    size_t i = 0;
    for (; i + 8 <= n; i += 8) { uint64_t w; memcpy(&w, p + i, 8); h = (h ^ w) * 0x9E3779B97F4A7C15ull; h ^= h >> 29; }
    for (; i < n; i++) h = (h ^ p[i]) * 1099511628211ull;
    return jlong(h ? h : 1);
}
J(jboolean, rewindPush) { return core && core->rewindPush(); }
J(jboolean, rewindPop) { return core && core->rewindPop(); }
J(void, rewindClear) { if (core) core->rewindClear(); }
J(void, cheats, jobjectArray codes) {
    if (!core) return;
    core->cheatReset();
    for (jsize i = 0; i < e->GetArrayLength(codes); i++) core->cheatSet(unsigned(i), true, str(e, jstring(e->GetObjectArrayElement(codes, i))).c_str());
}
/** every entry: key \t description \t current \t value|value|... */
J(jobjectArray, options) {
    size_t n = core ? core->options.size() : 0;
    jobjectArray a = e->NewObjectArray(jsize(n), e->FindClass("java/lang/String"), nullptr);
    for (size_t i = 0; i < n; i++) {
        auto &o = core->options[i];
        std::string s = o.key + "\t" + o.desc + "\t" + core->option(o.key) + "\t";
        for (size_t k = 0; k < o.values.size(); k++) s += (k ? "|" : "") + o.values[k];
        jstring j = jstr(e, s);
        e->SetObjectArrayElement(a, jsize(i), j);
        e->DeleteLocalRef(j);
    }
    return a;
}
J(void, setOption, jstring k, jstring v) { if (core) core->setOption(str(e, k), str(e, v)); }
J(jstring, message) {
    if (!core || core->messages.empty()) return nullptr;
    std::string s = core->messages.back();
    core->messages.clear();
    return jstr(e, s);
}
/** last picture as ARGB; result = width << 16 | height, 0 without picture */
J(jint, frame, jintArray out) {
    if (!core || core->pixels().empty()) return 0;
    size_t n = size_t(core->fw) * core->fh;
    if (size_t(e->GetArrayLength(out)) < n) return 0;
    std::vector<jint> v(n);
    if (core->bpp == 4) {
        auto *s = reinterpret_cast<const uint32_t *>(core->frame.data());
        for (size_t i = 0; i < n; i++) v[i] = jint(0xFF000000u | s[i]);
    } else {
        auto *s = reinterpret_cast<const uint16_t *>(core->frame.data());
        bool x = core->pixfmt == RETRO_PIXEL_FORMAT_0RGB1555;
        for (size_t i = 0; i < n; i++) {
            unsigned r = x ? s[i] >> 10 & 31 : s[i] >> 11, g6 = x ? (s[i] >> 5 & 31) << 1 : s[i] >> 5 & 63, b = s[i] & 31;
            v[i] = jint(0xFF000000u | (r << 3 | r >> 2) << 16 | (g6 << 2 | g6 >> 4) << 8 | (b << 3 | b >> 2));
        }
    }
    e->SetIntArrayRegion(out, 0, jsize(n), v.data());
    return jint(core->fw << 16 | core->fh);
}
J(jboolean, soundStart, jint latencyMs) {
    if (!core) return false;
    core->ring.target = int(core->sampleRate() * latencyMs / 1000);
    core->ring.clear();
    return snd.start();
}
J(void, soundStop) { snd.stop(); }
J(jboolean, soundBroken) { return snd.broken.load(); }
J(void, soundClear) { if (core) core->ring.clear(); }
J(void, soundVolume, jfloat v) { snd.volume = v; }

// The calling thread, the threads it has created and every later one use the fast processor cores only. The system forgets
// this when the app goes to the background, so the game calls it again and again; nothing happens while all is well.
J(jint, fastCores) {
    static cpu_set_t want;
    static int fast = -1;
    if (fast < 0) {
        int n = int(sysconf(_SC_NPROCESSORS_CONF)), best = 0;
        std::vector<int> cap(size_t(n), 0);
        for (int i = 0; i < n; i++) {
            char p[80];
            snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu%d/cpu_capacity", i);
            if (FILE *f = fopen(p, "r")) { if (fscanf(f, "%d", &cap[size_t(i)]) != 1) cap[size_t(i)] = 0; fclose(f); }
            best = std::max(best, cap[size_t(i)]);
        }
        CPU_ZERO(&want);
        fast = 0;
        for (int i = 0; i < n; i++) if (cap[size_t(i)] * 10 >= best * 7) { CPU_SET(i, &want); fast++; }
        if (best == 0 || fast < 2 || fast == n) fast = 0;
    }
    if (!fast) return 0;
    cpu_set_t now;
    if (sched_getaffinity(0, sizeof now, &now) == 0 && CPU_EQUAL(&now, &want)) return fast;
    if (sched_setaffinity(0, sizeof want, &want) != 0) return 0;      // still in the background
    char me[32] = "", c[32], p[64];
    if (FILE *f = fopen("/proc/thread-self/comm", "r")) { if (!fgets(me, sizeof me, f)) me[0] = 0; fclose(f); }
    if (DIR *d = me[0] ? opendir("/proc/self/task") : nullptr) {      // created threads carry the same name
        while (dirent *x = readdir(d)) {
            int tid = atoi(x->d_name);
            if (tid <= 0 || tid == drawThread) continue;
            snprintf(p, sizeof p, "/proc/self/task/%d/comm", tid);
            c[0] = 0;
            if (FILE *f = fopen(p, "r")) { if (!fgets(c, sizeof c, f)) c[0] = 0; fclose(f); }
            if (!strcmp(c, me)) sched_setaffinity(tid, sizeof want, &want);
        }
        closedir(d);
    }
    return fast;
}

// ---------------------------------------------------------------- plain C interface for add-ons (same thread as run)
// slot 0 = game on the screen, slot 1 = second game without picture and sound
#define X extern "C" __attribute__((visibility("default")))
static std::unique_ptr<Core> second;
X void *lume_memory(int slot, unsigned id, size_t *n) { auto *c = Core::current(slot); if (!c) return nullptr; *n = c->memorySize(id); return c->memory(id); }
X void *lume_bus(int slot, uint64_t a, uint64_t n) { auto *c = Core::current(slot); return c ? c->busPtr(a, n) : nullptr; }
X size_t lume_state_size(int slot) { auto *c = Core::current(slot); return c ? c->stateSize() : 0; }
X int lume_state_save(int slot, uint8_t *d, size_t n) {
    auto *c = Core::current(slot);
    if (!c) return 0;
    auto v = c->serialize();
    if (v.empty() || v.size() > n) return 0;
    memcpy(d, v.data(), v.size());
    return 1;
}
X int lume_state_load(int slot, const uint8_t *d, size_t n) { auto *c = Core::current(slot); return c && c->unserialize(d, n); }
X int lume_maps(int slot, uint64_t *out, int max) {
    int k = 0;
    if (auto *c = Core::current(slot)) for (auto &m : c->maps) {
        if (k >= max) break;
        out[k * 3] = m.start; out[k * 3 + 1] = m.len; out[k * 3 + 2] = reinterpret_cast<uint64_t>(m.ptr);
        k++;
    }
    return k;
}
X int lume_map_serial(int slot) { auto *c = Core::current(slot); return c ? c->mapSerial : -1; }
X double lume_rate(int slot, int what) { auto *c = Core::current(slot); return !c ? 0 : what ? c->sampleRate() : c->fps(); }
X int lume_open(const char *lib, const char *sys, const char *save, const char *const *kv, int n, int lang, const char *rom, char *err, int errLen) {
    if (second) return 0;
    std::map<std::string, std::string> o;
    for (int i = 0; i + 1 < n; i += 2) o[kv[i]] = kv[i + 1];
    second = std::make_unique<Core>(1);
    second->wantAudio = false;
    std::string s;
    if (second->open(lib, sys, save, o, lang, s) && second->load(rom, s)) return 1;
    second->close();
    second.reset();
    strncpy(err, s.c_str(), size_t(errLen - 1));
    err[errLen - 1] = 0;
    return 0;
}
X void lume_run(unsigned joy, int px, int py, int down) { if (!second) return; second->joypad = joy; second->px = int16_t(px); second->py = int16_t(py); second->pdown = down; second->run(); }
X const uint8_t *lume_frame(int slot, unsigned *w, unsigned *h, unsigned *bpp, int *fmt) {
    auto *c = Core::current(slot);
    if (!c || c->pixels().empty()) return nullptr;
    *w = c->fw; *h = c->fh; *bpp = c->bpp; *fmt = c->pixfmt;
    return c->frame.data();
}
X void lume_close() { if (second) second->close(); second.reset(); }
X void lume_audio_push(const int16_t *d, int n) { if (core) core->ring.push(d, size_t(n)); }
X int lume_audio_fill() { return core ? int(core->ring.fill()) : 0; }
/** Position of the 32-bit value a followed by b in a memory area (aligned), or -1. */
X int64_t lume_find_pair(int slot, unsigned id, uint32_t a, uint32_t b) {
    auto *c = Core::current(slot);
    if (!c) return -1;
    auto *p = reinterpret_cast<const uint32_t *>(c->memory(id));
    size_t n = c->memorySize(id) / 4;
    if (!p) return -1;
    const size_t B = 64;
    size_t i = 0;
    for (; i + B < n; i += B) {
        uint32_t hit = 0;
        for (size_t k = 0; k < B; k++) hit |= uint32_t(p[i + k] == a);
        if (hit) for (size_t k = 0; k < B; k++) if (p[i + k] == a && p[i + k + 1] == b) return int64_t(i + k) * 4;
    }
    for (; i + 1 < n; i++) if (p[i] == a && p[i + 1] == b) return int64_t(i) * 4;
    return -1;
}
