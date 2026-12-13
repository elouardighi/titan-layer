/* Raw CPUID register dump for manual decode. MSVC x64. */
#include <stdio.h>
#include <intrin.h>
static void dump(const char *name, int leaf, int sub) {
    int r[4];
    __cpuidex(r, leaf, sub);
    printf("%s EAX=%08X EBX=%08X ECX=%08X EDX=%08X\n", name, r[0], r[1], r[2], r[3]);
}
int main(void) {
    dump("leaf0", 0, 0);
    dump("leaf1", 1, 0);
    dump("leaf7.0", 7, 0);
    dump("leaf7.1", 7, 1);
    dump("leaf80000001", 0x80000001, 0);
    return 0;
}
