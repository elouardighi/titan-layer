/* Standalone Q4_K vecdot correctness: scalar generic vs Phase1B AVX512 v2 body. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <math.h>
#include <immintrin.h>

typedef struct { uint16_t d, dmin; uint8_t scales[12]; uint8_t qs[128]; } block_q4_K;
typedef struct { float d; int8_t qs[256]; int16_t bsums[16]; } block_q8_K;
#define QK_K 256
static float fp16tof(uint16_t h) { return _mm_cvtss_f32(_mm_cvtph_ps(_mm_set1_epi16((short) h))); }
static float hsum8_ps(__m256 a) {
    __m128 lo = _mm256_castps256_ps128(a), hi = _mm256_extractf128_ps(a, 1);
    __m128 s = _mm_add_ps(lo, hi);
    s = _mm_hadd_ps(s, s); s = _mm_hadd_ps(s, s);
    return _mm_cvtss_f32(s);
}

/* scalar generic adapted from ggml-cpu/quants.c */
static void vec_generic_q4k(int n, float *s, const block_q4_K *x, const block_q8_K *y) {
    static const uint32_t kmask1 = 0x3f3f3f3f, kmask2 = 0x0f0f0f0f, kmask3 = 0x03030303;
    const int nb = n / QK_K;
    uint32_t utmp[4];
    const uint8_t *scales = (const uint8_t *) &utmp[0];
    const uint8_t *mins   = (const uint8_t *) &utmp[2];
    int8_t aux8[QK_K]; int16_t aux16[8]; float sums[8] = {0}; int32_t aux32[8];
    float sumf = 0;
    for (int i = 0; i < nb; ++i) {
        const uint8_t *q4 = x[i].qs; const int8_t *q8 = y[i].qs;
        memset(aux32, 0, sizeof(aux32));
        int8_t *a = aux8;
        for (int j = 0; j < QK_K / 64; ++j) {
            for (int l = 0; l < 32; ++l) a[l] = (int8_t)(q4[l] & 0xF);
            a += 32;
            for (int l = 0; l < 32; ++l) a[l] = (int8_t)(q4[l] >> 4);
            a += 32; q4 += 32;
        }
        memcpy(utmp, x[i].scales, 12);
        utmp[3] = ((utmp[2] >> 4) & kmask2) | (((utmp[1] >> 6) & kmask3) << 4);
        const uint32_t uaux = utmp[1] & kmask1;
        utmp[1] = (utmp[2] & kmask2) | (((utmp[0] >> 6) & kmask3) << 4);
        utmp[2] = uaux; utmp[0] &= kmask1;
        int sumi = 0;
        for (int j = 0; j < QK_K / 16; ++j) sumi += y[i].bsums[j] * mins[j / 2];
        a = aux8; int is = 0;
        for (int j = 0; j < QK_K / 32; ++j) {
            int32_t scale = scales[is++];
            for (int l = 0; l < 8; ++l) aux16[l] = (int16_t)(q8[l] * a[l]);
            for (int l = 0; l < 8; ++l) aux32[l] += scale * aux16[l];
            q8 += 8; a += 8;
            for (int l = 0; l < 8; ++l) aux16[l] = (int16_t)(q8[l] * a[l]);
            for (int l = 0; l < 8; ++l) aux32[l] += scale * aux16[l];
            q8 += 8; a += 8;
            for (int l = 0; l < 8; ++l) aux16[l] = (int16_t)(q8[l] * a[l]);
            for (int l = 0; l < 8; ++l) aux32[l] += scale * aux16[l];
            q8 += 8; a += 8;
            for (int l = 0; l < 8; ++l) aux16[l] = (int16_t)(q8[l] * a[l]);
            for (int l = 0; l < 8; ++l) aux32[l] += scale * aux16[l];
            q8 += 8; a += 8;
        }
        const float d = fp16tof(x[i].d) * y[i].d;
        for (int l = 0; l < 8; ++l) sums[l] += d * aux32[l];
        const float dmin = fp16tof(x[i].dmin) * y[i].d;
        sumf -= dmin * sumi;
    }
    for (int l = 0; l < 8; ++l) sumf += sums[l];
    *s = sumf;
}

/* Phase1B AVX512 v2 body (verbatim logic from quants.c edit) */
static void vec_avx512_q4k(int n, float *s, const block_q4_K *x, const block_q8_K *y) {
    static const uint32_t kmask1 = 0x3f3f3f3f, kmask2 = 0x0f0f0f0f, kmask3 = 0x03030303;
    const int nb = n / QK_K;
    uint32_t utmp[4];
    const __m512i m4_512 = _mm512_set1_epi8(0xF);
    __m512 acc512 = _mm512_setzero_ps();
    __m128 acc_m = _mm_setzero_ps();
    for (int i = 0; i < nb; ++i) {
        const float d = y[i].d * fp16tof(x[i].d);
        const float dmin = -y[i].d * fp16tof(x[i].dmin);
        memcpy(utmp, x[i].scales, 12);
        utmp[3] = ((utmp[2] >> 4) & kmask2) | (((utmp[1] >> 6) & kmask3) << 4);
        const uint32_t uaux = utmp[1] & kmask1;
        utmp[1] = (utmp[2] & kmask2) | (((utmp[0] >> 6) & kmask3) << 4);
        utmp[2] = uaux; utmp[0] &= kmask1;
        const uint8_t *q4 = x[i].qs; const int8_t *q8 = y[i].qs;
        const __m256i mins_and_scales = _mm256_cvtepu8_epi16(_mm_set_epi32(utmp[3], utmp[2], utmp[1], utmp[0]));
        const __m256i q8sums = _mm256_loadu_si256((const __m256i*)y[i].bsums);
        const __m128i q8s = _mm_hadd_epi16(_mm256_extracti128_si256(q8sums, 0), _mm256_extracti128_si256(q8sums, 1));
        const __m128i prod = _mm_madd_epi16(_mm256_extracti128_si256(mins_and_scales, 1), q8s);
        acc_m = _mm_fmadd_ps(_mm_set1_ps(dmin), _mm_cvtepi32_ps(prod), acc_m);
        __m512i sumi = _mm512_setzero_si512();
        int16_t scv[16];
        _mm256_storeu_si256((__m256i *) scv, mins_and_scales);
        const __m512i idxA = _mm512_set_epi64(11,10,9,8,3,2,1,0);
        const __m512i idxB = _mm512_set_epi64(15,14,13,12,7,6,5,4);
        for (int j = 0; j < QK_K/128; ++j) {
            const int16_t s0 = scv[4*j+0], s1 = scv[4*j+1], s2 = scv[4*j+2], s3 = scv[4*j+3];
            const __m512i scale_lo = _mm512_mask_blend_epi16(0xFFFF0000, _mm512_set1_epi16(s0), _mm512_set1_epi16(s1));
            const __m512i scale_hi = _mm512_mask_blend_epi16(0xFFFF0000, _mm512_set1_epi16(s2), _mm512_set1_epi16(s3));
            const __m512i q4bits = _mm512_loadu_si512((const void *) q4); q4 += 64;
            const __m512i lo = _mm512_and_si512(q4bits, m4_512);
            const __m512i hi = _mm512_and_si512(_mm512_srli_epi16(q4bits, 4), m4_512);
            const __m512i q4l = _mm512_permutex2var_epi64(lo, idxA, hi); /* elems 0..63 */
            const __m512i q4h = _mm512_permutex2var_epi64(lo, idxB, hi); /* elems 64..127 */
            const __m512i q8l = _mm512_loadu_si512((const void *) q8); q8 += 64;
            __m512i p16l = _mm512_maddubs_epi16(q4l, q8l);
            p16l = _mm512_madd_epi16(scale_lo, p16l);
            const __m512i q8h = _mm512_loadu_si512((const void *) q8); q8 += 64;
            __m512i p16h = _mm512_maddubs_epi16(q4h, q8h);
            p16h = _mm512_madd_epi16(scale_hi, p16h);
            sumi = _mm512_add_epi32(sumi, _mm512_add_epi32(p16l, p16h));
        }
        acc512 = _mm512_fmadd_ps(_mm512_set1_ps(d), _mm512_cvtepi32_ps(sumi), acc512);
    }
    acc_m = _mm_add_ps(acc_m, _mm_movehl_ps(acc_m, acc_m));
    acc_m = _mm_add_ss(acc_m, _mm_movehdup_ps(acc_m));
    const __m256 acc256 = _mm256_add_ps(_mm512_castps512_ps256(acc512), _mm512_extractf32x8_ps(acc512, 1));
    *s = hsum8_ps(acc256) + _mm_cvtss_f32(acc_m);
}

int main(void) {
    /* blend semantics probe */
    {
        __m512i a = _mm512_set1_epi16(0x1111), b = _mm512_set1_epi16(0x2222);
        __m512i r = _mm512_mask_blend_epi16(0xFFFF0000, a, b);
        int16_t out[32]; _mm512_storeu_si512(out, r);
        printf("blend: epi16[0]=0x%04X epi16[16]=0x%04X (expect 1111 / 2222)\n", out[0], out[16]);
    }
    enum { N = 2048, NB = N / 256 };
    block_q4_K *x = calloc(NB, sizeof(block_q4_K));
    block_q8_K *y = calloc(NB, sizeof(block_q8_K));
    srand(12345);
    for (int i = 0; i < NB; i++) {
        uint16_t d = (uint16_t)(0x3800 + (rand() % 64));
        x[i].d = d; x[i].dmin = d;
        for (int k = 0; k < 12; k++) x[i].scales[k] = (uint8_t)(rand() % 256);
        for (int k = 0; k < 128; k++) x[i].qs[k] = (uint8_t)(rand() % 256);
        y[i].d = fp16tof(d);
        for (int k = 0; k < 256; k++) y[i].qs[k] = (int8_t)((rand() % 255) - 127);
        for (int k = 0; k < 16; k++) y[i].bsums[k] = (int16_t)((rand() % 129) - 64);
    }
    float sg = 0, sf = 0;
    vec_generic_q4k(N, &sg, x, y);
    vec_avx512_q4k(N, &sf, x, y);
    double rel = sg != 0 ? (sf - sg) / sg : (sf - sg);
    printf("generic=%.9g avx512=%.9g rel=%.3g -> %s\n", sg, sf, rel,
           (rel < 1e-4 && rel > -1e-4) ? "MATCH" : "MISMATCH");
    return 0;
}
