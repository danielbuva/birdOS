"""Independent analytical generator tick-period and channel routing oracle."""
# Static ordinary settings; period from documented TIA recurrence and AUDF+1.
# Explicit literal periods differ from the CA10d PCM-resampling test.
MODES=((1,2,45),(4,5,12),(5,7,16),(6,3,124),(8,0,511),
       (9,2,93),(10,4,155),(12,3,24),(13,5,36),(14,1,186))
MUTE=(4,0,0)
def cases():
    yield 'silence',(MUTE,MUTE),(0,0)
    for mode,d,period in MODES:
        yield f'left-{mode:x}',((mode,d,8),MUTE),(period,0)
        yield f'right-{mode:x}',(MUTE,(mode,d,5)),(0,period)
    for a,b in zip(MODES[::2],MODES[1::2]):
        for left,right in ((a,b),(b,a)):
            m,d,p=left;n,e,q=right
            yield f'dual-{m:x}-{n:x}',((m,d,8),(n,e,5)),(p,q)

def check(trace,period,volume):
    assert len(trace)==4096
    stable=trace[2048:]
    if not volume:
        assert stable==bytes(2048)
        return 0
    assert set(stable)=={0,volume}
    # Exact shortest positive recurrence in fixed post-settling window.
    # More than four complete cycles even for the 511-tick sequence.
    assert stable[:-period]==stable[period:],(period,volume)
    assert not any(stable[:-p]==stable[p:] for p in range(1,period)),(period,volume)
    return period
