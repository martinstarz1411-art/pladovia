// Pladovia - picture of cores that draw with the graphics chip. SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <cstdint>
#include <vector>
#include "libretro.h"

namespace lume {

/** OpenGL ES 3 context of the emulation thread, shares its textures with the drawing thread. The core draws into a
 *  framebuffer, every finished picture is copied into one of several textures. It never passes through the processor. */
class Hw {
    static constexpr int kRing = 6, kSize = 2048;
    EGLDisplay dpy_ = EGL_NO_DISPLAY;
    EGLContext ctx_ = EGL_NO_CONTEXT;
    EGLSurface surf_ = EGL_NO_SURFACE;
    GLuint fbo_ = 0, tex_ = 0, rb_ = 0, ringFbo_ = 0, ring_[kRing] = {};
    GLsync sync_[kRing] = {};
    unsigned w_ = 0, h_ = 0;
    int k_ = 0;

    static GLuint texture(GLsizei w, GLsizei h) {
        GLuint t = 0;
        glGenTextures(1, &t);
        glBindTexture(GL_TEXTURE_2D, t);
        glTexStorage2D(GL_TEXTURE_2D, 1, GL_RGBA8, w, h);
        for (GLenum p : {GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER}) glTexParameteri(GL_TEXTURE_2D, p, GL_LINEAR);
        for (GLenum p : {GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T}) glTexParameteri(GL_TEXTURE_2D, p, GL_CLAMP_TO_EDGE);
        return t;
    }
public:
    static inline EGLContext share = EGL_NO_CONTEXT;     // context of the drawing thread
    retro_hw_render_callback cb{};
    bool active = false;

    GLuint fbo() const { return fbo_; }
    GLuint picture() const { return w_ ? ring_[k_] : 0; }
    GLsync ready() const { return sync_[k_]; }

    bool create() {
        dpy_ = eglGetDisplay(EGL_DEFAULT_DISPLAY);
        eglInitialize(dpy_, nullptr, nullptr);
        const EGLint ca[] = {EGL_RENDERABLE_TYPE, 0x40 /* ES3 */, EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8, EGL_NONE};
        EGLConfig cfg;
        EGLint n = 0;
        if (share == EGL_NO_CONTEXT || !eglChooseConfig(dpy_, ca, &cfg, 1, &n) || n < 1) return false;
        const EGLint pa[] = {EGL_WIDTH, 16, EGL_HEIGHT, 16, EGL_NONE};
        surf_ = eglCreatePbufferSurface(dpy_, cfg, pa);
        for (int minor = 2; minor >= 0 && ctx_ == EGL_NO_CONTEXT; minor--) {
            const EGLint xa[] = {0x3098, 3, 0x30FB, minor, EGL_NONE};     // major, minor version
            ctx_ = eglCreateContext(dpy_, cfg, share, xa);
        }
        if (ctx_ == EGL_NO_CONTEXT || !eglMakeCurrent(dpy_, surf_, surf_, ctx_)) { destroy(); return false; }
        tex_ = texture(kSize, kSize);
        glBindTexture(GL_TEXTURE_2D, 0);
        glGenRenderbuffers(1, &rb_);
        glBindRenderbuffer(GL_RENDERBUFFER, rb_);
        glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, kSize, kSize);
        glGenFramebuffers(1, &ringFbo_);
        glGenFramebuffers(1, &fbo_);
        glBindFramebuffer(GL_FRAMEBUFFER, fbo_);
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex_, 0);
        glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, rb_);
        return active = glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE;
    }

    void bind() { if (active) glBindFramebuffer(GL_FRAMEBUFFER, fbo_); }

    /** Copies the finished picture (top row first) into the next texture. */
    bool take(unsigned w, unsigned h) {
        if (!w || !h || w > kSize || h > kSize) return false;
        GLint old = 0;
        if (w != w_ || h != h_) {
            glGetIntegerv(GL_TEXTURE_BINDING_2D, &old);
            glDeleteTextures(kRing, ring_);
            for (GLuint &t : ring_) t = texture(GLsizei(w), GLsizei(h));
            glBindTexture(GL_TEXTURE_2D, GLuint(old));
            w_ = w; h_ = h;
        }
        k_ = (k_ + 1) % kRing;
        GLboolean cut = glIsEnabled(GL_SCISSOR_TEST);
        if (cut) glDisable(GL_SCISSOR_TEST);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, fbo_);
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, ringFbo_);
        glFramebufferTexture2D(GL_DRAW_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, ring_[k_], 0);
        GLint a = cb.bottom_left_origin ? GLint(h) : 0, b = cb.bottom_left_origin ? 0 : GLint(h);
        glBlitFramebuffer(0, 0, GLint(w), GLint(h), 0, a, GLint(w), b, GL_COLOR_BUFFER_BIT, GL_NEAREST);
        glBindFramebuffer(GL_FRAMEBUFFER, fbo_);
        if (cut) glEnable(GL_SCISSOR_TEST);
        if (sync_[k_]) glDeleteSync(sync_[k_]);
        sync_[k_] = glFenceSync(GL_SYNC_GPU_COMMANDS_COMPLETE, 0);
        glFlush();
        return true;
    }

    /** The newest picture as B,G,R,x; slow, for screenshots and previews only. */
    void read(std::vector<uint8_t> &out) {
        if (!active || !w_) return;
        out.resize(size_t(w_) * h_ * 4);
        glBindFramebuffer(GL_READ_FRAMEBUFFER, ringFbo_);
        glFramebufferTexture2D(GL_READ_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, ring_[k_], 0);
        glPixelStorei(GL_PACK_ALIGNMENT, 4);
        glReadPixels(0, 0, GLsizei(w_), GLsizei(h_), GL_RGBA, GL_UNSIGNED_BYTE, out.data());
        glBindFramebuffer(GL_FRAMEBUFFER, fbo_);
        auto *p = reinterpret_cast<uint32_t *>(out.data());
        for (size_t i = 0; i < size_t(w_) * h_; i++) p[i] = (p[i] & 0xFF00FF00u) | (p[i] & 255) << 16 | (p[i] >> 16 & 255);
    }

    void destroy() {
        if (dpy_ == EGL_NO_DISPLAY) return;
        if (active) {
            for (GLsync s : sync_) if (s) glDeleteSync(s);
            glDeleteTextures(kRing, ring_); glDeleteTextures(1, &tex_); glDeleteRenderbuffers(1, &rb_);
        }
        eglMakeCurrent(dpy_, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        if (ctx_ != EGL_NO_CONTEXT) eglDestroyContext(dpy_, ctx_);
        if (surf_ != EGL_NO_SURFACE) eglDestroySurface(dpy_, surf_);
        *this = Hw();
    }
};

}  // namespace lume
