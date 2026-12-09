"""Validate transient counters and calculate same-source interface rates."""

import re


_NAMESPACE = re.compile(r'net:\[\d+\]')
_UINT64_MAX = 2**64 - 1


def interface_counters(raw):
    if not isinstance(raw, dict):
        return None
    stamp, namespace, interfaces = (raw.get(key) for key in ('sampled_ns', 'namespace', 'interfaces'))
    if (type(stamp) is not int or not 0 <= stamp <= _UINT64_MAX
            or not isinstance(namespace, str) or not _NAMESPACE.fullmatch(namespace)
            or not isinstance(interfaces, dict) or not interfaces):
        return None
    for name, row in interfaces.items():
        if (not isinstance(name, str) or not 1 <= len(name) <= 15 or name == 'lo'
                or not isinstance(row, list) or len(row) != 3
                or not all(type(value) is int and 0 <= value <= _UINT64_MAX for value in row)
                or not row[0]):
            return None
    return stamp, namespace, interfaces


def throughput(previous, current, max_age_ms):
    before_ns, before_namespace, before = previous
    after_ns, after_namespace, after = current
    seconds = (after_ns - before_ns) / 1_000_000_000
    if not 0 < seconds <= max_age_ms/1000 or before_namespace != after_namespace or before.keys() != after.keys():
        return None
    rates = []
    for name in sorted(after):
        old_index, old_rx, old_tx = before[name]
        index, rx, tx = after[name]
        if index != old_index or rx < old_rx or tx < old_tx:
            return None
        rates.append({'name':name, 'rx_bytes_per_second':(rx-old_rx)/seconds, 'tx_bytes_per_second':(tx-old_tx)/seconds})
    return {'sample_seconds':seconds, 'interfaces':rates}
