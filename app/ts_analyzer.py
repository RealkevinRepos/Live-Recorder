from pathlib import Path


VIDEO_TYPES = {0x01, 0x02, 0x10, 0x1B, 0x24, 0x42, 0xD1}
AUDIO_TYPES = {0x03, 0x04, 0x0F, 0x11, 0x81, 0x87, 0x8A}


def _parse_pat(section: bytes):
    if len(section) < 12 or section[0] != 0x00:
        return []
    end = max(8, len(section) - 4)
    pids = []
    pos = 8
    while pos + 4 <= end:
        program = (section[pos] << 8) | section[pos + 1]
        pid = ((section[pos + 2] & 0x1F) << 8) | section[pos + 3]
        if program:
            pids.append(pid)
        pos += 4
    return pids


def _parse_pmt(section: bytes):
    if len(section) < 16 or section[0] != 0x02:
        return None
    pcr_pid = ((section[8] & 0x1F) << 8) | section[9]
    info_len = ((section[10] & 0x0F) << 8) | section[11]
    pos = 12 + info_len
    end = max(pos, len(section) - 4)
    video, audio, other = [], [], []
    while pos + 5 <= end:
        stream_type = section[pos]
        pid = ((section[pos + 1] & 0x1F) << 8) | section[pos + 2]
        es_len = ((section[pos + 3] & 0x0F) << 8) | section[pos + 4]
        if stream_type in VIDEO_TYPES:
            video.append(pid)
        elif stream_type in AUDIO_TYPES:
            audio.append(pid)
        else:
            other.append(pid)
        pos += 5 + es_len
    return {"pcr_pid": pcr_pid, "video_pids": sorted(set(video)),
            "audio_pids": sorted(set(audio)), "other_pids": sorted(set(other))}


def analyze_ts(path, max_bytes=None, start_offset=0):
    path = Path(path)
    result = {
        "file_size": path.stat().st_size if path.exists() else 0,
        "packet_count": 0, "sync_errors": 0, "continuity_errors": 0,
        "duplicate_packets": 0, "pid_count": 0, "pcr_packets": 0,
        "pts_packets": 0, "dts_packets": 0, "has_pat": False, "has_pmt": False,
        "pmt_pids": [], "video_pids": [], "audio_pids": [], "pcr_pid": None,
        "warnings": []
    }
    if not path.exists() or result["file_size"] < 188:
        result["warnings"].append("文件小于一个完整 TS 包")
        return result

    continuity = {}
    pids = set()
    sections = {}
    pmt_pids = set()
    pmt_info = None
    bytes_read = 0
    carry = b""
    start_offset = max(0, min(int(start_offset), result["file_size"]))
    remaining = result["file_size"] - start_offset
    max_read = min(max_bytes, remaining) if max_bytes is not None else remaining

    with path.open("rb") as f:
        f.seek(start_offset)
        while bytes_read < max_read:
            chunk = f.read(min(1024 * 1024, max_read - bytes_read))
            if not chunk:
                break
            bytes_read += len(chunk)
            buf = carry + chunk
            pos = 0
            while pos + 188 <= len(buf):
                if buf[pos] != 0x47:
                    found = -1
                    scan_end = min(len(buf) - 188, pos + 188 * 4)
                    for candidate in range(pos + 1, scan_end + 1):
                        if buf[candidate] == 0x47 and (candidate + 188 >= len(buf) or buf[candidate + 188] == 0x47):
                            found = candidate
                            break
                    if found < 0:
                        break
                    result["sync_errors"] += found - pos
                    pos = found
                packet = buf[pos:pos + 188]
                if len(packet) < 188:
                    break
                pos += 188
                if packet[0] != 0x47:
                    result["sync_errors"] += 1
                    continue

                result["packet_count"] += 1
                pusi = bool(packet[1] & 0x40)
                pid = ((packet[1] & 0x1F) << 8) | packet[2]
                afc = (packet[3] >> 4) & 0x03
                cc = packet[3] & 0x0F
                pids.add(pid)
                has_payload = afc in (1, 3)
                has_adaptation = afc in (2, 3)
                payload_offset = 4
                discontinuity = False

                if has_adaptation and packet[4] > 0:
                    adaptation_len = packet[4]
                    flags = packet[5] if adaptation_len >= 1 else 0
                    discontinuity = bool(flags & 0x80)
                    if flags & 0x10 and adaptation_len >= 7:
                        result["pcr_packets"] += 1
                    payload_offset = min(188, 5 + adaptation_len)

                if has_payload:
                    if discontinuity:
                        continuity.pop(pid, None)
                    prev = continuity.get(pid)
                    if prev is not None:
                        expected = (prev + 1) & 0x0F
                        if cc == prev:
                            result["duplicate_packets"] += 1
                        elif cc != expected:
                            result["continuity_errors"] += 1
                    continuity[pid] = cc

                    payload = packet[payload_offset:]
                    if pusi and len(payload) >= 9 and payload[:3] == b"\x00\x00\x01":
                        pts_dts = (payload[7] >> 6) & 0x03
                        if pts_dts in (2, 3):
                            result["pts_packets"] += 1
                        if pts_dts == 3:
                            result["dts_packets"] += 1

                    if pid == 0 or pid in pmt_pids:
                        if pusi and payload:
                            pointer = payload[0]
                            start = 1 + pointer
                            section_data = payload[start:]
                            sections[pid] = bytearray(section_data)
                        elif pid in sections:
                            sections[pid].extend(payload)
                        data = sections.get(pid)
                        while data and len(data) >= 3:
                            if data[0] == 0xFF:
                                sections.pop(pid, None)
                                break
                            section_len = ((data[1] & 0x0F) << 8) | data[2]
                            total = 3 + section_len
                            if total < 8 or total > 4096:
                                sections.pop(pid, None)
                                break
                            if len(data) < total:
                                break
                            section = bytes(data[:total])
                            del data[:total]
                            if pid == 0 and section[0] == 0x00:
                                result["has_pat"] = True
                                pmt_pids.update(_parse_pat(section))
                            elif pid in pmt_pids and section[0] == 0x02:
                                parsed = _parse_pmt(section)
                                if parsed:
                                    result["has_pmt"] = True
                                    pmt_info = parsed
                        if data is not None and not data:
                            sections.pop(pid, None)
            carry = buf[pos:]
            if len(carry) > 187:
                carry = carry[-187:]

    result["sample_start_offset"] = start_offset
    result["sample_bytes_read"] = bytes_read
    result["pid_count"] = len(pids)
    result["pmt_pids"] = sorted(pmt_pids)
    if pmt_info:
        result["pcr_pid"] = pmt_info["pcr_pid"]
        result["video_pids"] = pmt_info["video_pids"]
        result["audio_pids"] = pmt_info["audio_pids"]
    if result["packet_count"] == 0:
        result["warnings"].append("未找到有效的 188 字节 MPEG-TS 同步包")
    if not result["has_pat"]:
        result["warnings"].append("未检测到 PAT")
    if pmt_pids and not result["has_pmt"]:
        result["warnings"].append("已检测到 PAT，但未检测到 PMT")
    if result["continuity_errors"]:
        result["warnings"].append(f"检测到 {result['continuity_errors']} 个 continuity counter 异常")
    if result["sync_errors"]:
        result["warnings"].append(f"检测到 {result['sync_errors']} 个同步字节异常/跳过字节")
    return result
