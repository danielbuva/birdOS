'''Independent row-major logical shade oracle; does not decode the cartridge.'''


def expected_eye(eye):
    # Reverse layering, independent per-pixel equation (no shared drawing code).
    center = 89 if eye == 0 else 111
    output = bytearray()
    for y in range(224):
        for x in range(384):
            if y < 24:
                shade = x // 24 % 4
            elif x < 8:
                shade = 3
            elif x >= 376:
                shade = 1
            elif x < 40:
                shade = ((y - 24) // 8 + eye) & 3
            elif 250 <= x < 337 and 166 + 4 * eye <= y < 184 + 4 * eye:
                shade = 3
            elif center + 46 <= x < center + 65 and 94 <= y < 105:
                shade = 3
            elif center + 20 <= x < center + 91 and 80 <= y < 119:
                shade = 2
            elif center <= x < center + 111 and 62 <= y < 137:
                shade = 1
            else:
                shade = 0
            output.append(shade)
    return bytes(output)
