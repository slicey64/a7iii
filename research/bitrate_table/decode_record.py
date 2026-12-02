#!/usr/bin/env python3
import struct
FW = "/Users/brennanprice/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
BASE = 0x635C6000
data = open(FW, "rb").read()
def off(va): return va-BASE
def u32(va): return struct.unpack_from("<I", data, off(va))[0]
def u16(va): return struct.unpack_from("<H", data, off(va))[0]

STRIDE=0x64
LO=0x63e34054
# print each record as 25 little-endian u32 words; flag words that look like W/H/fps
print("Per-record u32 words (offset:value). Looking for width(3840/1920/1280), height(2160/1080/720), fps(60/50/30/25/24)")
for idx,label in [(0,"97Mbps A"),(2,"57Mbps"),(10,"50Mbps"),(15,"24.5Mbps"),(17,"15.5Mbps"),(30,"12Mbps"),(52,"3Mbps")]:
    b=LO+idx*STRIDE
    words=[u32(b+o) for o in range(0,STRIDE,4)]
    print(f"\n--- idx {idx} {label} @ {b:#x} ---")
    for i,w in enumerate(words):
        o=i*4
        tag=""
        if w in (3840,1920,1280,4096,2160,1080,720,768): tag=" <-- DIM?"
        if w in (60,50,30,25,24,120,100,2997,2500,2398,5994,5000,24000,30000,60000): tag+=" <-- FPS?"
        print(f"  +{o:#04x} = {w:>10} (0x{w:08x}){tag}")
