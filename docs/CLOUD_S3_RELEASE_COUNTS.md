# S3 ordinary release-directory read counts (host, 2026-12-28)

Reviewed main: c6ccf8ba850e3e6709fbbcf6c6f89206e33a035d. Only the
test fixture changes. The original single-release fixture and default full
suite remain unchanged in behavior. The new independently selectable
positive lane uses the existing native observer and the same ordinary
fixture checks, then stops before absent, foreign and damaged volume cases.

With GCC 14.2, signed-index Debian mtools 4.0.48-1 and dosfstools 4.2-1.2,
run from the checkout (with these tools on PATH):

    python3 -B kernel/rocknix/tests/test-early-ahead.py --ordinary-release-counts

| Release directories | Logical advisory requests | Hint bytes |
|---:|---:|---:|
| 1 | 1 | 4096 |
| 2 | 2 | 8192 |
| 3 | 3 | 12288 |

These are observed logical requests into fixture directories, not physical
card transfers or a latency measurement. All three unchanged-file and
expected-mark checks passed. The original ordinary fixture assertions
also passed. No damaged/fault tests, guest, physical card, or production
change ran. This establishes the baseline, not a selected-only saving.

The authenticated signed Debian index was reused. The two package
archive SHA256 values were checked before rootless extraction:
mtools e7069109ce49f5a450caeca681e454f24dc412f9fdb289cde54e115162203760,
dosfstools 628551496a02e80eee83054b9c696b06ba8177159bf0afe9a5b4ab2fb94b1b41.
