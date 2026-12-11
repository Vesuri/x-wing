"""The shared re-hoster's struct fm_voice (src/audio/fm_paula.h) for ctypes: the commands the
effect player (fx_play.c) and the speech player (sb_play.c) fill for their lent voices."""
import ctypes as C

FM_STEPS = 4


class Step(C.Structure):
    _fields_ = [('loop', C.POINTER(C.c_int8)), ('bytes', C.c_uint16), ('volume', C.c_uint8)]


class Voice(C.Structure):
    _fields_ = [('loop', C.POINTER(C.c_int8)), ('bytes', C.c_uint16),
                ('period', C.c_uint16), ('volume', C.c_uint8),
                ('restart', C.c_uint8), ('channel', C.c_int8),
                ('steps', C.c_uint8), ('step', Step * FM_STEPS)]
