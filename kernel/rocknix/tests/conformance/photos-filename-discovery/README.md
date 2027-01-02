Host/ARM64 guest only.
Original Photos filename classifier replaced only in picture_name. All extension letters ASCII; process retains C locale (no setlocale in Photos or app kit).
All 15 ordinary extension classes, 256 case-varied names each, run twice on pinned ARM64 Clang 19.1.7/QEMU 10.0.13. Classification count exact and guest dispatch decreases for every class.
.jpg: 30473 -> 22788, accepted=256
.jpeg: 47625 -> 23812, accepted=256
.png: 50441 -> 23812, accepted=256
.heic: 62473 -> 23812, accepted=256
.heif: 79113 -> 25092, accepted=256
.webp: 81929 -> 24836, accepted=256
.gif: 89353 -> 24068, accepted=256
.bmp: 99081 -> 22788, accepted=256
.txt: 92681 -> 24324, accepted=0
.pdf: 94985 -> 24324, accepted=0
.webm: 99593 -> 25348, accepted=0
.json: 97289 -> 25348, accepted=0
.zip: 92681 -> 24324, accepted=0
.mp3: 92681 -> 24324, accepted=0
.mp4: 92681 -> 24324, accepted=0
Native existing album scan passed: 171 ordinary classification assertions, 4000 pictures/one album, 1000 albums, mixed 8 images/7 sidecars and legal bound paths. Actual folders() matched 30 complete rasters across 3 sizes and 10 languages using 3 generated albums and decoder stubs that abort if reached. No real media, decoder, worker, write/device or recipe edits.
Rejected alternative: completed-photo sampling had exact DONE frames and faster counts, but PREVIEW full-fit 12,233 -> 13,201, pan 12,277 -> 13,245, letterbox 23,825 -> 24,313. It is not in patch.

Run the retained ordinary classification and actual album-discovery gate:
```sh
python3 -B kernel/rocknix/tests/test-photo-album-work.py
```
Integrated root host gate passes all four ordinary album cases.
