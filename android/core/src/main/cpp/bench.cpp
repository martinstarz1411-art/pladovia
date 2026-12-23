// Pladovia - speed test on the command line. SPDX-License-Identifier: GPL-3.0-or-later
#include "core.h"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <unistd.h>
using Clock = std::chrono::steady_clock;
int main(int argc, char **argv) {   // bench core.so rom frames [state] [key=value...]
    if (argc < 4) return 1;
    std::map<std::string, std::string> o;
    std::string state;
    for (int i = 4; i < argc; i++) { char *e = strchr(argv[i], '='); if (e) o[std::string(argv[i], e - argv[i])] = e + 1; else state = argv[i]; }
    static lume::Core c;
    std::string err;
    if (!c.open(argv[1], ".", ".", o, 4, err) || !c.load(argv[2], err)) { printf("FEHLER %s\n", err.c_str()); return 2; }
    printf("%s %s fps=%.3f rate=%.0f\n", c.name.c_str(), c.version.c_str(), c.fps(), c.sampleRate());
    if (!state.empty()) {
        FILE *f = fopen(state.c_str(), "rb"); fseek(f, 0, SEEK_END); std::vector<uint8_t> b(ftell(f)); rewind(f); fread(b.data(), 1, b.size(), f); fclose(f);
        for (int i = 0; i < 5; i++) c.run();
        printf("state %zu/%zu -> %d\n", b.size(), c.stateSize(), c.unserialize(b.data(), b.size()));
    }
    int n = atoi(argv[3]);
    std::vector<double> t;
    uint64_t h = 1469598103934665603ull;
    FILE *hf = getenv("HASH") ? fopen(getenv("HASH"), "wb") : nullptr;
    auto a0 = Clock::now();
    for (int i = 0; i < n; i++) {
        if (state.empty()) c.joypad = (i / 20) % 3 == 0 ? (1u << 3) | (1u << 8) : 0;
        else c.joypad = (i / 60) % 2 ? 1u << 5 : 1u << 6;
        c.wantAudio = false;
        auto a = Clock::now(); c.run(); t.push_back(std::chrono::duration<double, std::milli>(Clock::now() - a).count());
        if (hf) { for (size_t k = 0; k + 8 <= c.frame.size(); k += 8) { uint64_t v; memcpy(&v, c.frame.data() + k, 8); h = (h ^ v) * 1099511628211ull; } fwrite(&h, 8, 1, hf); }
    }
    if (hf) { fclose(hf); printf("hash %016llx\n", (unsigned long long) h); }
    double s = std::chrono::duration<double>(Clock::now() - a0).count();
    std::sort(t.begin(), t.end());
    printf("%d Bilder in %.1f s = %.0f fps (%.2fx) median %.1f ms p95 %.1f p99 %.1f max %.1f, %ux%u, state %zu kB\n", n, s, n / s, n / s / c.fps(),
           t[n / 2], t[n * 95 / 100], t[n * 99 / 100], t[n - 1], c.fw, c.fh, c.stateSize() / 1024);
    if (c.stateSize() < 4000000) { auto a = Clock::now(); for (int i = 0; i < 100; i++) { c.run(); c.rewindPush(); }
        printf("mit Rewind: %.2f ms je Bild+Push, %zu Staende\n", std::chrono::duration<double, std::milli>(Clock::now() - a).count() / 100, c.rewindCount()); }
    for (auto &m : c.maps) printf("map %llx+%llx ", (unsigned long long) m.start, (unsigned long long) m.len);
    printf("\n");
    FILE *f = fopen("frame.raw", "wb"); fwrite(c.frame.data(), 1, c.frame.size(), f); fclose(f);
    for (auto &x : c.options) if (getenv("OPTS")) { printf("%s = %s [", x.key.c_str(), c.option(x.key).c_str()); for (auto &v : x.values) printf("%s|", v.c_str()); printf("]\n"); }
    fflush(stdout); _exit(0);
}
