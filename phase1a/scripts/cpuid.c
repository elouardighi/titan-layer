/* Minimal CPUID feature dump for Phase 1A environment record. MSVC x64. */
#include <stdio.h>
#include <intrin.h>

static void bit(const char *name, unsigned int reg, int b) {
    printf("%-28s %s\n", name, (reg >> b & 1u) ? "YES" : "no");
}
int main(void) {
    int r[4];
    char brand[49];
    __cpuid(r, 0x80000004); memcpy(brand, r, 16);
    __cpuid(r + 0, 0x80000002); /* overwritten below properly */
    int regs[4];
    __cpuid(regs, 0x80000002); memcpy(brand, regs, 16);
    __cpuid(regs, 0x80000003); memcpy(brand + 16, regs, 16);
    __cpuid(regs, 0x80000004); memcpy(brand + 32, regs, 16);
    brand[48] = 0;
    printf("brand: %s\n", brand);
    __cpuid(regs, 1);
    unsigned int ecx1 = regs[2], edx1 = regs[3];
    __cpuidex(regs, 7, 0);
    unsigned int ebx7 = regs[1], ecx7 = regs[2];
    __cpuidex(regs, 7, 1);
    unsigned int eax71 = regs[0];
    printf("-- leaf1 ECX --\n");
    bit("AVX", ecx1, 28); bit("FMA", ecx1, 12); bit("F16C", ecx1, 29);
    bit("AVX2(via leaf7 EBX)", ebx7, 5);
    printf("-- leaf7 sub0 EBX --\n");
    bit("AVX512F", ebx7, 16); bit("AVX512DQ", ebx7, 17); bit("AVX512BW", ebx7, 30);
    bit("AVX512VL", ebx7, 31); bit("AVX512VNNI", ebx7, 11); bit("AVX512VBMI", ebx7, 1);
    bit("AVX512VNNIW", ebx7, 2); bit("AVX512VPOPCNTDQ", ebx7, 14);
    printf("-- leaf7 sub0 ECX --\n");
    bit("AVX512VP2INTERSECT", ecx7, 8);
    printf("-- leaf7 sub1 EAX --\n");
    bit("AVX-VNNI", eax71, 4); bit("AVX512-BF16", eax71, 5);
    bit("AVX512VBMI2", eax71, 6); bit("AVX-VNNI-INT8", eax71, 4 + 0);
    printf("-- leaf1 EDX --\n");
    bit("SSE4.1", edx1, 19); bit("SSE4.2", edx1, 20);
    return 0;
}
