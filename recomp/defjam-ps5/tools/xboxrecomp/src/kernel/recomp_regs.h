/* recomp_regs.h -- the guest's registers as one thread-local block (RECOMP_REG_BLOCK; patch_reg_block.py).
 * Included by xbox_memory_layout.h and by the generated code's recomp_types.h, after RECOMP_TLS. */
#ifndef RECOMP_REGS_H
#define RECOMP_REGS_H
#include <stdint.h>
#ifndef RECOMP_XMM_DEFINED
#define RECOMP_XMM_DEFINED
typedef union RecompXmm { float f[4]; double d[2]; uint32_t u[4]; int32_t i[4]; uint64_t q[2]; } RecompXmm;
#endif
#ifndef RECOMP_MMX_DEFINED
#define RECOMP_MMX_DEFINED
typedef union RecompMmx { int8_t b[8]; uint8_t ub[8]; int16_t w[4]; uint16_t uw[4]; int32_t d[2]; uint32_t ud[2]; uint64_t q; } RecompMmx;
#endif
typedef struct RecompRegs {
    uint32_t r_eax, r_ecx, r_edx, r_esp, r_ebx, r_esi, r_edi, r_ebp, r_seh_ebp;
    uint32_t r_ret_va, r_ret_at, r_itail_site, r_eflags, r_fs_base;
    int      r_ret_low, r_df, r_fp_top, r_fp_cmp;
    uint16_t r_fp_control_word, r_fp_cc;
    double   r_fp_stack[8];
    RecompXmm r_xmm[8];
    RecompMmx r_mm[8];
} RecompRegs;
extern RECOMP_TLS RecompRegs g_regs;

/* Where a register is: the thread's block here, the function's argument in generated code (end of recomp_types.h). */
#define RECOMP_R (&g_regs)
#define g_eax (RECOMP_R->r_eax)
#define g_ecx (RECOMP_R->r_ecx)
#define g_edx (RECOMP_R->r_edx)
#define g_esp (RECOMP_R->r_esp)
#define g_ebx (RECOMP_R->r_ebx)
#define g_esi (RECOMP_R->r_esi)
#define g_edi (RECOMP_R->r_edi)
#define g_ebp (RECOMP_R->r_ebp)
#define g_seh_ebp (RECOMP_R->r_seh_ebp)
#define g_ret_va (RECOMP_R->r_ret_va)
#define g_ret_at (RECOMP_R->r_ret_at)
#define g_itail_site (RECOMP_R->r_itail_site)
#define g_eflags (RECOMP_R->r_eflags)
#define g_fs_base (RECOMP_R->r_fs_base)
#define g_ret_low (RECOMP_R->r_ret_low)
#define g_df (RECOMP_R->r_df)
#define g_fp_top (RECOMP_R->r_fp_top)
#define g_fp_cmp (RECOMP_R->r_fp_cmp)
#define g_fp_control_word (RECOMP_R->r_fp_control_word)
#define g_fp_cc (RECOMP_R->r_fp_cc)
#define g_fp_stack (RECOMP_R->r_fp_stack)
#define g_xmm0 (RECOMP_R->r_xmm[0])
#define g_mm0 (RECOMP_R->r_mm[0])
#define g_xmm1 (RECOMP_R->r_xmm[1])
#define g_mm1 (RECOMP_R->r_mm[1])
#define g_xmm2 (RECOMP_R->r_xmm[2])
#define g_mm2 (RECOMP_R->r_mm[2])
#define g_xmm3 (RECOMP_R->r_xmm[3])
#define g_mm3 (RECOMP_R->r_mm[3])
#define g_xmm4 (RECOMP_R->r_xmm[4])
#define g_mm4 (RECOMP_R->r_mm[4])
#define g_xmm5 (RECOMP_R->r_xmm[5])
#define g_mm5 (RECOMP_R->r_mm[5])
#define g_xmm6 (RECOMP_R->r_xmm[6])
#define g_mm6 (RECOMP_R->r_mm[6])
#define g_xmm7 (RECOMP_R->r_xmm[7])
#define g_mm7 (RECOMP_R->r_mm[7])

#if defined(RECOMP_NO_RESTRICT)                             /* a file whose functions are too large to optimise with it */
#define RECOMP_RESTRICT
#elif defined(_MSC_VER)
#define RECOMP_RESTRICT __restrict
#else
#define RECOMP_RESTRICT __restrict__
#endif
#define RECOMP_PARAM  RecompRegs *RECOMP_RESTRICT _R        /* a translated function's parameter list */
#define RECOMP_ARG    _R                                    /* and what it passes on */
/* From host code: call a translated function on this thread's registers. A host function reached the same way (a kernel
 * call) takes no parameter and ignores this one, in both calling conventions. */
#define RECOMP_CALL_GUEST(fn) (((void (*)(RecompRegs *))(fn))(&g_regs))
#endif
