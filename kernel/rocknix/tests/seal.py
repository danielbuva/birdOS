"""What configurator/publish-update.py makes of a file, for the tests: AES-256-GCM
tied to its name, through the libcrypto that unlock.py opens it with."""
from ctypes import byref, c_int, c_void_p, create_string_buffer
import os

import unlock


def seal(key, name, body):
    lib, nonce, name = unlock.library(), os.urandom(12), name.encode()
    for call in ("EncryptInit_ex", "EncryptUpdate", "EncryptFinal_ex"):
        getattr(lib, "EVP_"+call).argtypes = getattr(lib, "EVP_"+call.replace("En", "De")).argtypes
    out, tag, length = create_string_buffer(len(body)+16), create_string_buffer(16), c_int()
    ctx = lib.EVP_CIPHER_CTX_new()
    assert (lib.EVP_EncryptInit_ex(ctx, lib.EVP_aes_256_gcm(), None, key, nonce) == 1
            and lib.EVP_EncryptUpdate(ctx, None, byref(length), name, len(name)) == 1
            and lib.EVP_EncryptUpdate(ctx, out, byref(length), body, len(body)) == 1
            and lib.EVP_EncryptFinal_ex(ctx, tag, byref(length)) == 1
            and lib.EVP_CIPHER_CTX_ctrl(ctx, 0x10, 16, tag) == 1)  # EVP_CTRL_GCM_GET_TAG
    lib.EVP_CIPHER_CTX_free(ctx)
    return nonce+out.raw[:len(body)]+tag.raw
