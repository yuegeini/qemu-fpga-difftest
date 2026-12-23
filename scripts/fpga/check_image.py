"""Structural checks on the Nexys4 DDR SCR1 memory map and configuration files."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def bitstream(path):
    data = path.read_bytes()
    i = 2 + int.from_bytes(data[:2], "big")
    require(data[i:i+2] == b"\x00\x01", "Invalid BIT magic")
    i += 2
    fields = {}
    for key in b"abcde":
        require(data[i] == key, f"Bad BIT field {chr(key)}")
        n = 4 if key == ord("e") else 2
        size = int.from_bytes(data[i+1:i+1+n], "big")
        i += n + 1
        fields[chr(key)] = data[i:i+size]
        i += size
    require(i == len(data), "BIT length mismatch")
    require(b"7a100tcsg324" in fields["b"], "Wrong FPGA in BIT header")
    require(b"\xaa\x99\x55\x66" in fields["e"][:512], "Missing sync word")
    print(path.name, fields["a"].rstrip(b"\0"), fields["b"].rstrip(b"\0"), size, "payload bytes")
    return fields["e"]


def read_mcs(path):
    payload = bytearray()
    base = 0
    eof = False
    with path.open() as stream:
        for index, line in enumerate(stream, 1):
            require(not eof and line.startswith(":"), f"MCS line {index}")
            rec = bytes.fromhex(line[1:])
            require(len(rec) == rec[0]+5 and sum(rec) % 256 == 0, f"MCS checksum/size {index}")
            addr = int.from_bytes(rec[1:3], "big")
            if rec[3] == 4:
                base = int.from_bytes(rec[4:-1], "big") << 16
            elif rec[3] == 0:
                require(base + addr == len(payload), f"MCS address gap {index}")
                payload.extend(rec[4:-1])
            elif rec[3] == 1:
                eof = True
            else:
                raise ValueError(f"Unknown MCS record {index}")
    require(eof, "No MCS terminator")
    return payload


def check(directory, mem):
    image = mem.read_text().split()
    require(image[0] == "@00000000", "Unexpected MEM offset")
    sram = bytes.fromhex("".join(image[1:]))
    require(len(sram) == 65536 and any(sram[0xff00:0xff04]), "Invalid boot SRAM")
    space = ET.parse(directory / "blk_mem_gen_0.mmi").find("./Processor/AddressSpace")
    require(int(space.get("Begin")) == 0 and int(space.get("End")) == 65535, "MMI range")
    lanes = space.findall("./BusBlock/BitLane")
    require(len({lane.get("Placement") for lane in lanes}) == len(lanes) == 16, "MMI BRAM count")
    bits = []
    for lane in lanes:
        addr = lane.find("AddressRange")
        require((addr.get("Begin"), addr.get("End")) == ("0", "16383"), "Invalid SRAM depth")
        width = lane.find("DataWidth")
        bits.extend(range(int(width.get("LSB")), int(width.get("MSB")) + 1))
    require(sorted(bits) == list(range(32)), "MMI incomplete or repeated data lanes")
    print("SRAM 64 KiB, 16 BRAM placements, 32 data bits, MEM at reset:", sram[0xff00:0xff04].hex())
    raw = bitstream(directory / "nexys4ddr_scr1.bit")
    updated = bitstream(directory / "nexys4ddr_scr1_new.bit")
    require(raw != updated, "SRAM update left the payload unchanged")
    mcs = read_mcs(directory / "nexys4ddr_scr1_new.mcs")
    require(mcs == updated, "Flash payload differs from updated BIT")
    print("PASS: payload changed after updatemem, MCS checksums and data match updated BIT")


if __name__ == "__main__":
    check(Path(sys.argv[1]), Path(sys.argv[2]))
