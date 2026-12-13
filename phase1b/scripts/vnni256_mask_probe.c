/* EVEX ymm VNNI probe via masked intrinsics. */
#define __AVX512VNNI__ 1
#include <stdio.h>
#include <stdint.h>
#include <immintrin.h>

int main(void) {
    const int8_t a[32] = {1,2,3,4,5,6,7,8};
    const uint8_t u[32] = {10,20,30,40,50,60,70,80};
    __m256i av = _mm256_loadu_si256((const __m256i *)u);
    __m256i bv = _mm256_loadu_si256((const __m256i *)a);
    __m256i acc = _mm256_mask_dpbusd_epi32(_mm256_setzero_si256(), 0xFF, av, bv);
    int32_t out[8];
    _mm256_storeu_si256((__m256i *)out, acc);
    printf("masked ymm dpbusd lane0=%d lane1=%d (expect 300/1740)\n", out[0], out[1]);
    const int8_t na[32] = {-1,-2,-3,-4,0,0,0,0};
    __m256i nv = _mm256_loadu_si256((const __m256i *)na);
    __m256i ax = _mm256_sign_epi8(nv, nv);
    __m256i sy = _mm256_sign_epi8(bv, nv);
    __m256i acc2 = _mm256_mask_dpbusd_epi32(_mm256_setzero_si256(), 0xFF, ax, sy);
    _mm256_storeu_si256((__m256i *)out, acc2);
    /* lane0: (-1*1)+(-2*2)+(-3*3)+(-4*4) with sign trick = -(1+4+9+16) = -30 */
    printf("masked ymm dpbusd+sign lane0=%d (expect -30)\n", out[0]);
    printf("MASKED_YMM_VNNI_OK\n");
    return 0;
}
