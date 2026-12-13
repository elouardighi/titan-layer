/* VNNI feasibility probe: define __AVX512VNNI__ before immintrin, call dpbusd. */
#define __AVX512VNNI__ 1
#include <stdio.h>
#include <stdint.h>
#include <immintrin.h>

int main(void) {
    const int8_t a[64] = {1,2,3,4,5,6,7,8};
    const uint8_t u[64] = {10,20,30,40,50,60,70,80};
    __m512i av = _mm512_loadu_si512((const void *)u);
    __m512i bv = _mm512_loadu_si512((const void *)a);
    __m512i acc = _mm512_dpbusd_epi32(_mm512_setzero_si512(), av, bv);
    int32_t out[16];
    _mm512_storeu_si512(out, acc);
    /* lane0 = 10*1+20*2+30*3+40*4 = 300 ; lane1 = 50*5+60*6+70*7+80*8 = 1740 */
    printf("lane0=%d lane1=%d lane2=%d\n", out[0], out[1], out[2]);
    printf(out[0] == 300 && out[1] == 1740 ? "VNNI_OK\n" : "VNNI_WRONG_RESULT\n");
    return 0;
}
