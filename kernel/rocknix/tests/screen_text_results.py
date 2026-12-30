"""Check the shared audit reporting protocol for ordinary display fixtures."""
def check_text_audit(result, width, language, fixture, states, ceiling):
    seen = {}
    total_runs = total_cuts = 0
    for line in result.stdout.splitlines():
        if not line.startswith("TEXT_AUDIT "):
            continue
        _, name, state, runs, screen, box, overlap, missing, substitutes, cuts, allowed = line.split()
        state = int(state)
        assert name == fixture and state not in seen, (width, language, line)
        assert int(runs)>0, (width, language, line)
        values = tuple(map(int,(screen,box,overlap,missing,cuts)))
        cap = ceiling(width,language,state)
        assert all(a<=b for a,b in zip(values,cap)), (width,language,line,cap,result.stderr)
        seen[state] = values
        total_runs += int(runs)
        total_cuts += int(allowed)
    assert sorted(seen)==list(range(states)), (fixture,width,language,seen)
    existing = sum(any(v) for v in seen.values())
    print(f"TEXT {fixture} {width} {language}: {states} states, {total_runs} runs, "
          f"{existing} known-finding states, {total_cuts} allowed cuts")
