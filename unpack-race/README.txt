Times zstd against two Brotli halves on a handheld (source tools/a53/unpack-race.c).
Copy the four files to memory (/tmp), menu open, stable power. Writes nothing.
  ./unpack-race whole.zst half.0.br half.1.br 23.8 8
Kept: "after the last byte" for both ways. Brotli has 18.6 ms less to read.
