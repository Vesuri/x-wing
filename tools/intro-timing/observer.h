#ifndef XWING_INTRO_OBSERVER_H
#define XWING_INTRO_OBSERVER_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif
void intro_display_queue(uint32_t serial);
void intro_display_show(uint32_t serial);
void intro_ready(void);
void intro_convert_begin(void);
void intro_convert_end(uint32_t pixels);
void intro_sample(uint32_t field, uint32_t linear, uint32_t bytes, uint32_t rate, uint32_t replaced);
#ifdef __cplusplus
}
#endif
#endif
