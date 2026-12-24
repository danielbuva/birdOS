#!/usr/bin/env python3
"""The quail's moods as one loop: python3 animate.py OUT.mp4 [set]. Needs ffmpeg and Playwright."""
import math
import os
import subprocess
import sys
import tempfile

from drawing import svg
from quail import FRONT_VIEW, POSES, REST, SETS, SIDE, pose, quail, shadow

FPS, SIZE = 25, 720
FLOOR = '#CFE0FA'
CROUCH = pose(wide=1.09, tall=.88)

# When a pose is reached, how long the way there takes, and whether it swings past the mark and back.
KEYS = [
    (0.0, REST, 0, False),
    (1.1, {**POSES['hello'], 'turn': FRONT_VIEW}, .28, True),
    (2.6, {**REST, 'turn': SIDE}, .25, False),
    (3.0, {**POSES['startled'], 'turn': FRONT_VIEW}, .14, True),
    (3.9, POSES['unimpressed'], .35, True),
    (5.3, CROUCH, .16, False),
    (5.5, {**POSES['excited'], 'turn': SIDE}, .18, True),
    (5.85, {**CROUCH, 'turn': SIDE}, .16, False),
    (6.03, {**POSES['excited'], 'turn': SIDE}, .18, True),
    (6.45, POSES['happy'], .24, True),
    (7.7, {**POSES['sleepy'], 'turn': FRONT_VIEW}, .8, False),
    (9.9, REST, .22, True),
    (10.4, REST, 0, False),
]
LENGTH = KEYS[-1][0]


def ease(t, swing):
    t = min(1, max(0, t))
    if swing:
        return 1 + 2.7 * (t - 1) ** 3 + 1.7 * (t - 1) ** 2
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    out = {k: a[k] + (b[k] - a[k]) * t for k in a if k != 'feather'}
    out['feather'] = tuple(x + (y - x) * t for x, y in zip(a['feather'], b['feather']))
    for k in ('open', 'gasp', 'eye', 'flat', 'smile'):
        out[k] = min(1, max(0, out[k]))
    out['up'] = max(0, out['up'])
    out['turn'] = min(SIDE, max(FRONT_VIEW, out['turn']))
    return out


def at_time(t):
    p = KEYS[0][1]
    for start, goal, way, swing in KEYS[1:]:
        if t >= start - way:
            p = mix(p, goal, ease((t - start + way) / way, swing) if way else 1)
    p = dict(p)
    if 1.1 < t < 2.35:  # a nod hello from side to side
        p['lean'] += 4 * math.sin((t - 1.1) * 10)
    if 6.45 < t < 7.0:  # a sway from side to side
        p['lean'] += 4 * math.sin((t - 6.45) * 11)
    if t < 7.7 or t > 9.9:
        breath = .008 * math.sin(t * 2 * math.pi * 4 / LENGTH)
    else:
        breath = .022 * math.sin((t - 7.7) * 2 * math.pi / 1.1)
    p['tall'] += breath
    p['wide'] -= breath * .6
    for blink in (.55, 4.6):
        if abs(t - blink) < .07:
            p['eye'] = 0
    return p


SHOOT = """
const {chromium} = require('playwright'), fs = require('fs');
(async () => {
  const [dir, count, size] = process.argv.slice(2);
  const browser = await chromium.launch(), page = await browser.newPage({viewport: {width: +size, height: +size}});
  await page.setContent('<style>body{margin:0}svg{display:block}</style><div id="a"></div>');
  for (let i = 0; i < +count; i++) {
    const text = fs.readFileSync(`${dir}/${i}.svg`, 'utf8');
    await page.evaluate(s => { document.getElementById('a').innerHTML = s; }, text);
    await page.screenshot({path: `${dir}/${i}.jpg`, type: 'jpeg', quality: 95});
  }
  await browser.close();
})();
"""


def main():
    target, colors = sys.argv[1], SETS[sys.argv[2] if len(sys.argv) > 2 else 'persimmon']
    count = round(LENGTH * FPS)
    with tempfile.TemporaryDirectory() as work:
        for i in range(count):
            p = at_time(i / FPS)
            text = svg(SIZE, SIZE, shadow(p) + quail(p, colors), box='-60 -92 336 336')
            with open(os.path.join(work, f'{i}.svg'), 'w') as f:
                f.write(text.replace('<svg ', f'<svg style="background:{FLOOR}" ', 1))
        script = os.path.join(work, 'shoot.js')
        with open(script, 'w') as f:
            f.write(SHOOT)
        subprocess.run(['node', script, work, str(count), str(SIZE)], check=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-framerate', str(FPS), '-i', os.path.join(work, '%d.jpg'),
                        '-c:v', 'libx264', '-crf', '16', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', target], check=True)


if __name__ == '__main__':
    main()
