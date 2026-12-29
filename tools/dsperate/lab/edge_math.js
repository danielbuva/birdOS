// SPDX-License-Identifier: GPL-3.0-or-later
// Optional, independent arithmetic check for fixed-sides and segments. No emulator link.
// Run with node edge_math.js. fixed_cases.cpp checks the compiled renderer.
'use strict'

function check(condition, message) {
  if (!condition) throw new Error(message)
}

// Validate the absolute displacement for each signed side against stepping.
// Both are relative to the top X. The right vertical side moves left by one
// on any accepted pair. The two exceptions in the walker (a shared vertical
// and right X = 0) are outside the accepted region.
function fill(positions, h, right, fault) {
  let checked = 0
  for (let d = 1 - h; d < h; ++d) {
    const offset = (192 + d) * 192
    const neg = d < 0
    const step = Math.abs(d * Math.trunc(262144 / h))
    const xmin = Math.min(0, d)
    const xmax = Math.max(0, d) - Number(d !== 0)
    let cursor = neg ? 262144 : 0
    const inc = fault === 'quotient' ? Math.floor(262144 * Math.abs(d) / h)
                                      : Math.abs(d) * (Math.floor(4194304 / h) >> 4)
    const start = neg || (right && !inc) ? -1 : 0
    for (let y = 0; y < h; ++y, cursor += step) {
      let x = neg ? -(cursor >> 18) : cursor >> 18
      x = Math.max(xmin, Math.min(xmax, x))
      if (right && !step) --x
      let coverage = ((cursor >> 9) + (step >> 10)) >> 4
      if ((coverage >> 5) !== (cursor >> 18)) coverage = 31
      coverage &= 31
      if (!step) coverage = 31
      else if (neg === right) coverage = 31 - coverage

      const dx = y * inc
      const pos = start + (neg ? -(dx >> 18) : dx >> 18)
      let aa = (((dx >> 9) & 511) + (inc >> 10)) >> 4
      aa = fault === 'wrap' ? aa & 31 : Math.min(31, aa)
      if (neg === right || !inc) aa = 31 - aa
      if (x !== pos || aa !== coverage) {
        throw new Error(`h=${h} d=${d} right=${right} row=${y} x=${x}/${pos} aa=${coverage}/${aa}`)
      }
      positions[offset + y] = pos
      ++checked
    }
  }
  return checked
}

function checkConnectors() {
  for (let n = 2; n <= 255; ++n) {
    const step = n * 262144
    const dx = step - 131072
    const length = (dx >> 18) - ((dx - step) >> 18)
    const first = (dx >> 18) - length + 1
    const cov = Math.trunc(((first << 10) + 511) / n)
    const packed = 0x80000000 | ((cov & 1023) << 12) | (Math.trunc(1024 / n) & 1023)
    const direct = 0x80000000 | (Math.floor(511 / n) << 12) | Math.floor(1024 / n)
    check(length === n && (dx >> 18) === n - 1 && packed === direct, 'connector ' + n)
  }
}

function checkSides(fault = '') {
  const left = new Int16Array(384 * 192)
  const right = new Int16Array(384 * 192)
  let sides = 0, pairs = 0, rows = 0, ties = 0
  for (let h = 1; h <= 192; ++h) {
    sides += fill(left, h, false, fault)
    if (fault === 'bias') {
      for (let d = 1 - h; d < 0; ++d) ++left[(192 + d) * 192]
    }
    // Check the one-row connector first, while right still holds h - 1.
    for (let cap = 1; cap >= 0; --cap) {
      if (!cap) sides += fill(right, h, true, fault)
      for (let a = 1 - h; a < h; ++a) {
        for (let b = 1 - h + cap; b < h - cap; ++b) {
          // More separation only increases right X. Check the closest pair
          // with ordered endpoints and room for both sides on screen.
          const gap = cap ? Math.max(2, Math.max(0, a) - Math.min(0, b))
                          : a === b ? 1 : Math.max(0, a - b)
          if (gap + Math.max(0, b) - Math.min(0, a) > 255) continue
          const l = 192 * (192 + a), r = 192 * (192 + b) - cap
          ++pairs
          rows += h - cap
          for (let y = cap; y < h; ++y) {
            const xl = left[l + y], xr = right[r + y] + gap
            if (xl > xr) throw new Error(`crossed h=${h} a=${a} b=${b} cap=${cap} y=${y}`)
            if (xl === xr) ++ties
          }
        }
      }
    }
  }
  return [sides, pairs, rows, ties]
}

// For the linear segment path, verify both ends of every possible
// quotient interval. High multiplication is monotone in each interval.
// Products are below 2^49, exact integers in a JavaScript Number.
function checkLinear(fault = '') {
  let cases = 0
  for (let h = 2; h <= 255; ++h) {
    const inv = fault === 'truncate' ? Math.floor(2 ** 32 / h) : Math.ceil(2 ** 32 / h)
    function divide(n) {
      const sign = fault === 'unsigned' ? 0 : n >> 31
      return Math.floor(((n ^ sign) >>> 0) * inv / 2 ** 32) ^ sign
    }
    for (let q = 0; q <= 65535; ++q) {
      const lo = q * h, hi = lo + h - 1
      if (divide(lo) !== q || divide(hi) !== q || divide(-1 - lo) !== -1 - q ||
          divide(-1 - hi) !== -1 - q) {
        throw new Error(`linear h=${h} q=${q}`)
      }
      cases += 4
    }
  }
  return cases
}

// Once Z has been reduced to ten significant bits, all that matters
// before restoring its scale is the quotient for the selected row.
// Compare the two directions with the unsigned 32-bit coefficients.
function checkDepth(fault = '') {
  let cases = 0
  for (let h = 1; h <= 255; ++h) {
    const inv = Math.floor(2 ** 22 / h)
    for (let d = 0; d <= 1023; ++d) {
      const step = d * inv, base = h * step
      const falling = fault === 'reverse' ? step : -step
      for (let k = 0; k <= h; ++k) {
        const up = Math.imul(k, step) >>> 22
        const down = (base + Math.imul(k, falling)) >>> 22
        if (up !== Math.floor(d * k * inv / 2 ** 22) ||
            down !== Math.floor(d * (h - k) * inv / 2 ** 22)) {
          throw new Error(`depth h=${h} d=${d} k=${k}`)
        }
        cases += 2
      }
    }
  }
  return cases
}
// The perspective numerator loses its high bits before division.
// For every height and row, choose both parities of W0 on either
// side of each possible wrap. Use exact integer arithmetic for the
// reference (the largest product is below 2^37).
function checkPerspective(fault = '') {
  const limit = 2 ** 20 - 1
  const seconds = [0, 1, 2, 3, 2 * limit, 2 * limit + 1]
  let checks = 0, zeros = 0, wraps = 0
  for (let h = 1; h <= 255; ++h) {
    for (let k = 0; k <= h; ++k) {
      const firsts = [0, 1, limit]
      for (let i = 2 ** 23; i <= k * limit; i += 2 ** 23) {
        const at = Math.ceil(i / k)
        firsts.push(at - 1, at)
        ++wraps
      }
      for (const a of firsts) {
        for (const w0 of [2 * a, 2 * a + 1]) {
          for (const w1 of seconds) {
            const round = w0 % 2 === 1 && w1 % 2 === 0
            const n = (k * a * 512) % 2 ** 32
            const d = k * (a + Number(round)) + (h - k) * Math.floor(w1 / 2)
            const expected = d ? Math.floor(n / d) : 0
            const mul = (w0 >> 1) << 9
            const add = fault === 'parity' ? a - (w1 >> 1)
                                           : ((w0 + (w0 & ~w1 & 1)) >> 1) - (w1 >> 1)
            const den = ((w1 >> 1) * h + Math.imul(k, add)) >>> 0
            const num = fault === 'wide' ? k * mul : Math.imul(k, mul) >>> 0
            const value = den ? Math.trunc(num / den) : Number(fault === 'zero')
            if (value !== expected || value > 512 || den >= 2 ** 28) {
              throw new Error(`perspective h=${h} k=${k} W=${w0}/${w1} f=${expected}/${value}`)
            }
            ++checks
            if (!den) ++zeros
          }
        }
      }
    }
  }
  return [checks, zeros, wraps]
}

for (const [run, name, witness] of [
  [checkLinear, 'truncate', 'linear h=3 q=1'],
  [checkLinear, 'unsigned', 'linear h=2 q=0'],
  [checkDepth, 'reverse', 'depth h=1 d=1 k=1'],
  [checkPerspective, 'wide', 'perspective h=9 k=9 W=2097150/0 f=56/512'],
  [checkPerspective, 'zero', 'perspective h=1 k=0 W=0/0 f=0/1'],
  [checkPerspective, 'parity', 'perspective h=1 k=1 W=3/0 f=256/512'],
  [checkSides, 'bias', 'crossed h=2 a=-1 b=0 cap=0 y=0'],
  [checkSides, 'quotient', 'h=6 d=-3 right=false row=0 x=-1/-1 aa=7/8'],
  [checkSides, 'wrap', 'h=4 d=-3 right=false row=1 x=-1/-1 aa=31/4'],
]) {
  let caught = false
  try {
    run(name)
  } catch (error) {
    if (error.message !== witness) throw error
    caught = true
  }
  check(caught, 'missed ' + name)
}
const linear = checkLinear(), depth = checkDepth()
check(linear === 66584576 && depth === 67368960, 'incomplete segment sweep')
console.log(`${linear} signed quotient boundaries, ${depth} depth steps, 3 faults caught`)
const [factors, zeros, wraps] = checkPerspective()
check(factors === 9136092 && zeros === 102510 && wraps === 331328, 'incomplete perspective sweep')
console.log(`${factors} factors, ${zeros} zero divisors, ${wraps} wrap boundaries, 3 faults caught`)
checkConnectors()
const [sides, pairs, rows, ties] = checkSides()
check(sides === 9473984 && pairs === 17747841 && rows === 2523400288 && ties === 24127346,
      'incomplete sweep')
console.log(`${sides} side rows, 254 connectors, ${pairs} pairs, ${rows} rows, ${ties} ties, 3 faults caught`)
