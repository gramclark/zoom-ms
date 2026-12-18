#include <stdint.h>
#include "zoom_params.h"

#pragma CODE_SECTION(Fx_DLY_Ripcord, ".audio")
void Fx_DLY_Ripcord(uintptr_t *ctx)
{
    const float *params = (const float *)ctx[1];
    const float *fx = (const float *)ctx[5];
    float *out = (float *)ctx[6];
    unsigned int *magic_src = (unsigned int *)ctx[12];
    unsigned int *magic_dst = *(unsigned int **)ctx[11];
    float left, right;
    unsigned i;

    *magic_dst = *magic_src;
    if (!(params[0] >= 0.5f)) return;

    left = zoom_param_norm01(params[5], 1.0f);
    right = zoom_param_norm01(params[6], 1.0f);
    if (params[7] >= 0.005f) right = -right;
    for (i = 0; i < 8u; ++i) {
        float tap = fx[i];
        out[i] += tap * left;
        out[i + 8u] += tap * right;
    }
}

int ZDL_GetLabel_2(unsigned int value, char *out)
{
    if (value) {
        out[0] = 'F'; out[1] = 'l'; out[2] = 'i'; out[3] = 'p'; out[4] = 0;
        return 4;
    }
    out[0] = 'N'; out[1] = 'o'; out[2] = 'r'; out[3] = 'm'; out[4] = 0;
    return 4;
}
