"""Open one AES-256-GCM piece of the testers' channel (docs/ONE_BUILD_UPDATE.md, "A testers' channel").

A handheld has neither AES in Python nor an openssl command, so this calls the
system's libcrypto. Nothing is returned unless the piece's tag is right.
"""
import ctypes
from ctypes import byref, c_int, c_void_p

IVLEN, SET_TAG = 0x9, 0x11  # EVP_CTRL_GCM_*


def library():
    lib = ctypes.CDLL("libcrypto.so.3")
    for name in ("EVP_CIPHER_CTX_new", "EVP_aes_256_gcm"):
        getattr(lib, name).restype = c_void_p
    lib.EVP_CIPHER_CTX_free.argtypes = [c_void_p]
    lib.EVP_CIPHER_CTX_ctrl.argtypes = [c_void_p, c_int, c_int, c_void_p]
    lib.EVP_DecryptInit_ex.argtypes = [c_void_p]*5
    lib.EVP_DecryptUpdate.argtypes = [c_void_p, c_void_p, ctypes.POINTER(c_int), c_void_p, c_int]
    lib.EVP_DecryptFinal_ex.argtypes = [c_void_p, c_void_p, ctypes.POINTER(c_int)]
    return lib


def piece(key, name, sealed):
    """12 bytes of nonce, the bytes, 16 of tag, tied to the name. ValueError if anything differs."""
    if len(key) != 32 or len(sealed) < 28:
        raise ValueError("damaged download, try again")
    lib = library()
    nonce, body, tag, name = sealed[:12], sealed[12:-16], sealed[-16:], name.encode()
    out, length = ctypes.create_string_buffer(len(body) + 16), c_int()
    ctx = lib.EVP_CIPHER_CTX_new()
    try:
        good = (ctx and lib.EVP_DecryptInit_ex(ctx, lib.EVP_aes_256_gcm(), None, None, None) == 1
                and lib.EVP_CIPHER_CTX_ctrl(ctx, IVLEN, len(nonce), None) == 1
                and lib.EVP_DecryptInit_ex(ctx, None, None, key, nonce) == 1
                and lib.EVP_DecryptUpdate(ctx, None, byref(length), name, len(name)) == 1
                and lib.EVP_DecryptUpdate(ctx, out, byref(length), body, len(body)) == 1
                and length.value == len(body)
                and lib.EVP_CIPHER_CTX_ctrl(ctx, SET_TAG, len(tag), tag) == 1
                and lib.EVP_DecryptFinal_ex(ctx, out, byref(length)) == 1)
    finally:
        lib.EVP_CIPHER_CTX_free(ctx)
    if not good:
        raise ValueError("damaged download, try again")
    return ctypes.string_at(out, len(body))
