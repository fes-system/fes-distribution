#include <linux/arm-smccc.h>
void fake_smc(unsigned long a0, unsigned long a1, unsigned long a2, unsigned long a3, unsigned long a4, unsigned long a5, unsigned long a6, unsigned long a7, struct arm_smccc_res *res);
#undef arm_smccc_smc
#define arm_smccc_smc(...) fake_smc(__VA_ARGS__)
