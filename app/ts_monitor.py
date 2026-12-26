"""Bounded HTTP media relay with MPEG-TS input statistics and resynchronization."""


class TSMonitor:
    def __init__(self):
        self.pending = b""
        self.previous = {}
        self.stats = {"bytes": 0, "packets": 0, "continuity_errors": 0,
                      "sync_losses": 0, "discarded_bytes": 0, "connections": 0}

    def feed(self, chunk, final=False):
        self.stats["bytes"] += len(chunk)
        data = self.pending + chunk
        pos = 0
        out = bytearray()
        while len(data) - pos >= 188:
            if data[pos] != 0x47:
                # Find a run of three sync bytes before accepting a new boundary.
                found = None
                end = len(data) - 376
                for i in range(pos + 1, max(pos + 1, end)):
                    if data[i] == data[i+188] == data[i+376] == 0x47:
                        found = i
                        break
                if found is None:
                    keep = 0 if final else min(376, len(data) - pos)
                    dropped = len(data) - pos - keep
                    if dropped:
                        self.stats["sync_losses"] += 1
                        self.stats["discarded_bytes"] += dropped
                    pos += dropped
                    break
                self.stats["sync_losses"] += 1
                self.stats["discarded_bytes"] += found - pos
                pos = found
                continue
            packet = data[pos:pos+188]
            pid = ((packet[1] & 31) << 8) | packet[2]
            mode = (packet[3] >> 4) & 3
            cc = packet[3] & 15
            if pid != 8191 and mode & 1:
                disc = bool(mode & 2 and packet[4] > 0 and packet[5] & 128)
                prev = self.previous.get(pid)
                if prev and not disc and cc != (prev[0]+1) % 16 and not (cc == prev[0] and packet == prev[1]):
                    self.stats["continuity_errors"] += 1
                self.previous[pid] = (cc, packet)
            self.stats["packets"] += 1
            out.extend(packet)
            pos += 188
        self.pending = data[pos:]
        if final:
            self.stats["discarded_bytes"] += len(self.pending)
            self.pending = b""
        return bytes(out)


def is_ts(data):
    return any(all(i+j*188 < len(data) and data[i+j*188] == 0x47 for j in range(5))
               for i in range(min(188, len(data))))

