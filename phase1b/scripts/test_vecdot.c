/* Unit test: ggml_vec_dot_q4_K_q8_K (dll) vs generic reference. Modes: dll path arg. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <windows.h>

typedef void (*vecdot_fn)(int n, float *s, size_t bs, const void *vx, size_t bx, const void *vy, size_t by, int nrc);

int main(int argc, char **argv) {
    const char *dllpath = argv[1];
    char dirbuf[1024];
    strncpy(dirbuf, dllpath, sizeof(dirbuf) - 1);
    char *slash = strrchr(dirbuf, '\\');
    if (slash) *slash = 0;
    SetDllDirectoryA(dirbuf);
    HMODULE h = LoadLibraryA(dllpath);
    if (!h) { printf("load failed %lu\n", GetLastError()); return 1; }
    vecdot_fn fast = (vecdot_fn) GetProcAddress(h, "ggml_vec_dot_q4_K_q8_K");
    vecdot_fn gen  = (vecdot_fn) GetProcAddress(h, "ggml_vec_dot_q4_K_q8_K_generic");
    printf("fast=%p gen=%p\n", (void*)fast, (void*)gen);
    if (!fast || !gen) { return 2; }
    enum { N = 2048, NB = N / 256 };
    /* block_q4_K = 144 bytes: d(2) dmin(2) scales(12) qs(128); block_q8_K = 2+256+32=290 (packed-ish; use 288+pad via stride 290-> use 292 alignment safe: allocate with stride from ggml: use 290 and hope packing matches; safer: allocate NB*512 buffers and stride by actual struct via offsets below) */
    const int XS = 144, YS = 290;
    uint8_t *x = calloc(NB, XS), *y = calloc(NB, YS);
    srand(12345);
    for (int i = 0; i < NB; i++) {
        uint8_t *bx = x + i * XS, *by = y + i * YS;
        /* d, dmin as fp16 ~0.0625 (0x3800) with small variation */
        uint16_t d = (uint16_t)(0x3800 + (rand() % 64));
        memcpy(bx + 0, &d, 2); memcpy(bx + 2, &d, 2);
        for (int k = 4; k < 16; k++) bx[k] = (uint8_t)(rand() % 256);
        for (int k = 16; k < 144; k++) bx[k] = (uint8_t)(rand() % 256);
        memcpy(by + 0, &d, 2);
        for (int k = 2; k < 258; k++) by[k] = (uint8_t)((rand() % 255) - 127);
        for (int k = 258; k < 290; k++) by[k] = (uint8_t)(rand() % 256);
    }
    float s_fast = 0, s_gen = 0;
    fast(N, &s_fast, 0, x, XS, y, YS, 1);
    gen(N, &s_gen, 0, x, XS, y, YS, 1);
    double diff = s_fast - s_gen;
    double rel = s_gen != 0 ? diff / s_gen : diff;
    printf("fast=%.9g gen=%.9g diff=%.9g rel=%.3g\n", s_fast, s_gen, diff, rel);
    printf("%s\n", (rel < 1e-4 && rel > -1e-4) ? "MATCH" : "MISMATCH");
    return 0;
}
