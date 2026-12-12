"""Map records in the single-section, fixed-width WDC5 files used by Forever.

FileDataIDs and layout hashes checked against wowdev/WoWDBDefs. Read just
the columns the renderer needs. Reject unfamiliar layouts and keyed sections.
"""
import struct


# FileDataID: (layout hash, number of leading columns needed)
TABLES = {
    1957217: (0xEAE7DA2A, 2),  # UiMapXMapArt
    1957210: (0x2DA5B77B, 4),  # UiMapArtTile
    1957202: (0x3AE7D144, 3),  # UiMapArt
    1957208: (0x3F597F5A, 5),  # UiMapArtStyleLayer
    1957219: (0xC9CC8DFB, 7),  # UiMapAssignment
    1134579: (0x9A196494, 6),  # WorldMapOverlay
    1957212: (0x2C843422, 4),  # WorldMapOverlayTile
}


def rows(data, table):
    """Yield (ID, parent relation, fields) including copy records."""
    layout, needed = TABLES[table]
    if data[:8] != b"WDC5\x05\0\0\0":
        raise ValueError("Unsupported DB2 version")
    (count, fields, size, strings, _, actual, _, _, _, flags, id_index, total,
     _, _, info, common, palettes, sections) = struct.unpack_from("<9IHH7I", data, 136)
    if (layout != actual or sections != 1 or flags & 1 or info != total * 24
            or needed > total or not size):
        raise ValueError("Unsupported DB2 layout for %d" % table)
    key, offset, number, _, _, id_size, relations, sparse, copies = struct.unpack_from("<Q8I", data, 204)
    if key or sparse or number != count or id_size not in (0, count * 4):
        raise ValueError("Unsupported DB2 section")
    meta = 244 + fields * 4
    palette = meta + info
    shared = palette + palettes
    index = offset + size * count + strings
    copy = index + id_size
    parents = copy + 8 * copies
    if shared + common > offset or parents + relations > len(data):
        raise ValueError("Truncated DB2 section")
    links = {}
    if relations:
        length = struct.unpack_from("<I", data, parents)[0]
        if 12 + length * 8 != relations:
            raise ValueError("Invalid parent relation")
        for parent, row in struct.iter_unpack("<II", data[parents+12:parents+relations]):
            links[row] = parent

    columns = []
    for field in range(needed):
        bit, width, extra, kind, default, _, _ = struct.unpack_from("<HH5I", data, meta + field * 24)
        values = {}
        if kind == 3:
            values = [v for v, in struct.iter_unpack("<i", data[palette:palette+extra])]
            palette += extra
        elif kind == 2:
            values = dict(struct.iter_unpack("<II", data[shared:shared+extra]))
            shared += extra
        elif kind not in (0, 1, 5) or bit + width > size * 8:
            raise ValueError("Unsupported map column")
        columns.append((bit, width, kind, default, values))

    originals = {}
    for i in range(count):
        pos = offset + i * size
        record = int.from_bytes(data[pos:pos+size], "little")
        row_id = struct.unpack_from("<I", data, index + 4*i)[0] if id_size else None
        result = []
        for field, (bit, width, kind, default, values) in enumerate(columns):
            value = (record >> bit) & ((1 << width) - 1)
            if kind == 0 and table == 1957219:
                value = struct.unpack_from("<%df" % (width // 32), data, pos + bit // 8)
            elif kind == 2:
                value = values.get(row_id, default)
            elif kind == 3:
                value = values[value]
            elif kind == 5 and value & (1 << (width - 1)):
                value -= 1 << width
            if not id_size and field == id_index:
                row_id = value
            result.append(value)
        if copies:
            originals[row_id] = links.get(i), result
        yield row_id, links.get(i), result
    for new, old in struct.iter_unpack("<II", data[copy:parents]):
        yield new, *originals[old]
