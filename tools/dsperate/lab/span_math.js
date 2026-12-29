// SPDX-License-Identifier: GPL-3.0-or-later
// Independent arithmetic checks for live AArch64 perspective and Z lanes.
// Run with node span_math.js. --fault=high, --fault=low and --fault=z
// discard individual corrections and must fail.
'use strict'

const fault = process.argv[2]
if (process.argv.length > 3 || (fault && !['--fault=high', '--fault=low', '--fault=z'].includes(fault))) {
  throw Error('use --fault=high, --fault=low or --fault=z')
}
function depth () {
  let rows = 0
  for (let n = 1; n <= 256; ++n) {
    const reciprocal = Math.floor(2 ** 22 / n)
    const increment = reciprocal * 16
    // Ascending spans visit k=0 to n-1, descending spans k=n to 1.
    for (let k = 0; k <= n; ++k) {
      const pitch = (fault === '--fault=z' ? k + 1 : k) * increment
      const scale = k * reciprocal
      // A 24-bit endpoint difference loses nine low bits.
      for (let d = 0; d < 32768; ++d) {
        // Both products are exact in binary64. Each has fewer
        // than 39 significant bits before the shifts.
        const hi = Math.floor(pitch * (d << 14) / (2 ** 31))
        const ref = Math.floor(d * scale / (2 ** 13))
        if (hi !== ref) throw Error(`Z n=${n}, k=${k}, d=${d}, got ${hi}, want ${ref}`)
        ++rows
      }
    }
  }
  console.log('Z products', rows)
}

// The positive float significand lies in [1/2,1). FRECPE rounds the
// reciprocal at the midpoint of each of 256 buckets. There is no tie:
// the denominator of the midpoint reciprocal is odd.
function reciprocal (i) { return Math.round(2 ** 18 / (2 * i + 1)) / 256 }
function check (num, den, r) {
  const q = Math.trunc(Math.fround(Math.fround(num) * Math.fround(r)))
  const rem = (num - Math.imul(q, den)) | 0
  const result = q + (fault === '--fault=high' ? 0 : rem >> 31) +
    Number(fault !== '--fault=low' && rem >= den)
  const ref = Math.floor(num / den)
  if (result !== ref) throw Error(`N=${num}, D=${den}, q=${q}, rem=${rem}, got ${result}, want ${ref}`)
  return rem
}

function estimate (den) {
  const power = 2 ** (32 - Math.clz32(den))
  return reciprocal(Math.floor(512 * den / power)) / power
}

function perspective () {
  let lower = 0
  let upper = 0
  for (let i = 256; i < 512; ++i) {
    const r = reciprocal(i)
    lower = Math.min(lower, r * i / 512 - 1)
    upper = Math.max(upper, r * (i + 1) / 512 - 1)
  }
  // Include a full single-precision ulp for the multiply.
  const bound = Math.max(-lower, upper) * 256 + 2 ** -15
  if (bound >= 1) throw Error('one correction need not suffice')
  console.log('relative error', lower, upper, 'absolute bound', bound)
  // Reachable at x = 1 on a two-dot span with unequal W. Both
  // cases are checked against the actual ARM code in span_cases.
  check(120 * 256, 121, estimate(121))
  check(256, 4, estimate(4))
  let high = 0
  let low = 0
  let cases = 0
  for (let den = 1; den <= 256 * 65535; ++den) {
    const r = estimate(den)
    for (let i = 0; i < 7; ++i) {
      let a
      switch (i) {
        case 0: a = den - 1; break
        case 1: a = den >> 1; break
        case 2: a = Math.ceil(255 * den / 256); break
        case 3: a = Math.floor((den - 1) / 3); break
        case 4: a = Math.floor(113 * den / 256); break
        case 5: a = Math.floor((den * den % 56131) * den / 56131); break
        case 6: a = 0; break
      }
      if (a >= den) continue
      const rem = check(256 * a, den, r)
      high += Number(rem < 0)
      low += Number(rem >= den)
      ++cases
    }
  }
  if (!high || !low) throw Error('no correction coverage')
  console.log('quotients', cases, 'high', high, 'low', low)
}
if (fault !== '--fault=z') perspective()
depth()
