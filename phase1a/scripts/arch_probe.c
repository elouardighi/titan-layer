/* Which SIMD macros does this MSVC invocation define? Match ggml-cpu variant flags. */
#include <stdio.h>
#ifdef __AVX__
#define __AVX___VAL 1
#else
#define __AVX___VAL 0
#endif
#ifdef __AVX2__
#define __AVX2___VAL 1
#else
#define __AVX2___VAL 0
#endif
#ifdef __FMA__
#define __FMA___VAL 1
#else
#define __FMA___VAL 0
#endif
#ifdef __F16C__
#define __F16C___VAL 1
#else
#define __F16C___VAL 0
#endif
#ifdef __AVX512F__
#define __AVX512F___VAL 1
#else
#define __AVX512F___VAL 0
#endif
#ifdef __AVX512DQ__
#define __AVX512DQ___VAL 1
#else
#define __AVX512DQ___VAL 0
#endif
#ifdef __AVX512BW__
#define __AVX512BW___VAL 1
#else
#define __AVX512BW___VAL 0
#endif
#ifdef __AVX512VL__
#define __AVX512VL___VAL 1
#else
#define __AVX512VL___VAL 0
#endif
#ifdef __AVX512CD__
#define __AVX512CD___VAL 1
#else
#define __AVX512CD___VAL 0
#endif
#ifdef __AVX512VNNI__
#define __AVX512VNNI___VAL 1
#else
#define __AVX512VNNI___VAL 0
#endif
#ifdef __AVX512VBMI__
#define __AVX512VBMI___VAL 1
#else
#define __AVX512VBMI___VAL 0
#endif
#ifdef __AVX512VBMI2__
#define __AVX512VBMI2___VAL 1
#else
#define __AVX512VBMI2___VAL 0
#endif
#ifdef __AVX512BF16__
#define __AVX512BF16___VAL 1
#else
#define __AVX512BF16___VAL 0
#endif
#ifdef __AVX512VPOPCNTDQ__
#define __AVX512VPOPCNTDQ___VAL 1
#else
#define __AVX512VPOPCNTDQ___VAL 0
#endif
#ifdef __AVXVNNI__
#define __AVXVNNI___VAL 1
#else
#define __AVXVNNI___VAL 0
#endif
#ifdef __AVX512IFMA__
#define __AVX512IFMA___VAL 1
#else
#define __AVX512IFMA___VAL 0
#endif
int main(void) {
    printf("%-24s %d\n", "__AVX__", __AVX___VAL);
    printf("%-24s %d\n", "__AVX2__", __AVX2___VAL);
    printf("%-24s %d\n", "__FMA__", __FMA___VAL);
    printf("%-24s %d\n", "__F16C__", __F16C___VAL);
    printf("%-24s %d\n", "__AVX512F__", __AVX512F___VAL);
    printf("%-24s %d\n", "__AVX512DQ__", __AVX512DQ___VAL);
    printf("%-24s %d\n", "__AVX512BW__", __AVX512BW___VAL);
    printf("%-24s %d\n", "__AVX512VL__", __AVX512VL___VAL);
    printf("%-24s %d\n", "__AVX512CD__", __AVX512CD___VAL);
    printf("%-24s %d\n", "__AVX512VNNI__", __AVX512VNNI___VAL);
    printf("%-24s %d\n", "__AVX512VBMI__", __AVX512VBMI___VAL);
    printf("%-24s %d\n", "__AVX512VBMI2__", __AVX512VBMI2___VAL);
    printf("%-24s %d\n", "__AVX512BF16__", __AVX512BF16___VAL);
    printf("%-24s %d\n", "__AVX512VPOPCNTDQ__", __AVX512VPOPCNTDQ___VAL);
    printf("%-24s %d\n", "__AVXVNNI__", __AVXVNNI___VAL);
    printf("%-24s %d\n", "__AVX512IFMA__", __AVX512IFMA___VAL);
    return 0;
}
