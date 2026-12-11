#pragma once
#include <stdint.h>
#include <string.h>
#define get_unaligned(p) ({ struct __attribute__((packed)) { __typeof__(*(p)) value; } const *item=(const void *)(p); item->value; })
#define put_unaligned(v,p) do { struct __attribute__((packed)) { __typeof__(*(p)) value; } *item=(void *)(p); item->value=(v); } while(0)
static inline uint16_t get_unaligned_le16(const void*p){uint16_t v;memcpy(&v,p,2);return v;}
static inline uint32_t get_unaligned_le32(const void*p){uint32_t v;memcpy(&v,p,4);return v;}
