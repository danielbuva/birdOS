"""Independent normal timer cadence bounds and marker geometry."""
import importlib.util
from pathlib import Path
from fractions import Fraction

spec=importlib.util.spec_from_file_location('stereo_oracle',Path(__file__).resolve().parents[1]/'ca12-vb-video/oracle.py')
stereo=importlib.util.module_from_spec(spec)
spec.loader.exec_module(stereo)
# The public Beetle VB interface documents 50.27 Hz; assume its two decimal
# precision gives ±0.005 Hz. One count extra allowance for polling phase at
# each endpoint is independent of the observed output.
FREQ_LOW=Fraction(50265,1000)
FREQ_HIGH=Fraction(50275,1000)
TICKS={'100us':10000,'20us':50000}

def bounds(mode,frames):
    if mode=='stopped':return 0,0
    lower=frames*TICKS[mode]/FREQ_HIGH
    upper=frames*TICKS[mode]/FREQ_LOW
    return lower.numerator//lower.denominator - 1, -(-upper.numerator//upper.denominator)+1

def expected(eye,timer,frame):
    out=bytearray(stereo.expected_eye(eye))
    for y in range(192,204):
        value=timer if y<196 else frame if y>=200 else 0
        bit_count=16 if y<196 else 8
        for x in range(48,48+16*bit_count):
            bit,cell=divmod(x-48,16)
            if cell<4 and (value>>bit)&1:
                out[y*384+x]=3
    return bytes(out)
