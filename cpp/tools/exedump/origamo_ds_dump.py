#!/usr/bin/env python3
"""Strict MZ/load-image and ORIGAMO DS-relative data inspector."""
import argparse, struct, sys
from pathlib import Path

KNOWN = {0x2A26: b'theme.xmi\0', 0x2A3C: b'.itm\0', 0x2A41: b'game.pal\0'}

class Image:
    def __init__(self, path):
        self.path=Path(path); self.file=self.path.read_bytes()
        if len(self.file)<28 or self.file[:2]!=b'MZ': raise ValueError('not an MZ executable')
        cblp,cp,_,cparhdr=struct.unpack_from('<HHHH',self.file,2)
        self.header_size=cparhdr*16
        self.exe_size=(cp-1)*512+(cblp or 512)
        if self.exe_size != len(self.file): raise ValueError(f'MZ size {self.exe_size} != file size {len(self.file)}')
        self.load=self.file[self.header_size:self.exe_size]
        hits=[]; at=0
        while True:
            at=self.load.find(b'.itm\0',at)
            if at<0: break
            hits.append(at); at+=1
        if len(hits)!=1: raise ValueError(f'expected one .itm literal, found {len(hits)}')
        self.ds_image_base=hits[0]-0x2A3C
        self.ds_file_base=self.header_size+self.ds_image_base
        for off,val in KNOWN.items():
            if self.ds(off,len(val)) != val: raise ValueError(f'DS base validation failed at {off:04x}')
    def ds(self,off,n):
        if off<0 or n<0 or self.ds_image_base+off+n>len(self.load): raise ValueError('DS read out of bounds')
        return self.load[self.ds_image_base+off:self.ds_image_base+off+n]
    def word(self,off): return struct.unpack('<H',self.ds(off,2))[0]
    def cstring(self,off,limit=256):
        raw=self.ds(off,min(limit,len(self.load)-self.ds_image_base-off)); end=raw.find(0)
        if end<0: raise ValueError(f'unterminated string at DS:{off:04x}')
        try:return raw[:end].decode('ascii')
        except UnicodeDecodeError as e: raise ValueError(f'non-ASCII string at DS:{off:04x}') from e
    def ptr_table(self,off,count):
        return [(i,self.word(off+2*i),self.cstring(self.word(off+2*i))) for i in range(count)]

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('exe'); sub=ap.add_subparsers(dest='cmd',required=True)
    sub.add_parser('info')
    p=sub.add_parser('bytes'); p.add_argument('offset',type=lambda x:int(x,0)); p.add_argument('length',type=lambda x:int(x,0))
    p=sub.add_parser('strings'); p.add_argument('offset',type=lambda x:int(x,0)); p.add_argument('count',type=int)
    p=sub.add_parser('records'); p.add_argument('offset',type=lambda x:int(x,0)); p.add_argument('count',type=int); p.add_argument('--stride',type=lambda x:int(x,0),default=16)
    a=ap.parse_args(); im=Image(a.exe)
    if a.cmd=='info':
        print(f'file_size={len(im.file)} header_size=0x{im.header_size:x} load_size=0x{len(im.load):x}')
        print(f'ds_image_base=0x{im.ds_image_base:x} ds_file_base=0x{im.ds_file_base:x}')
        for o,v in KNOWN.items(): print(f'DS:{o:04x}={v[:-1].decode()}')
    elif a.cmd=='bytes':
        data=im.ds(a.offset,a.length)
        for i in range(0,len(data),16): print(f'{a.offset+i:04x}: '+data[i:i+16].hex(' '))
    elif a.cmd=='strings':
        for i,p,s in im.ptr_table(a.offset,a.count): print(f'{i:3d} {p:04x} {s}')
    else:
        if a.stride%2: raise ValueError('stride must be even')
        for i in range(a.count):
            words=struct.unpack('<'+'H'*(a.stride//2),im.ds(a.offset+i*a.stride,a.stride))
            print(f'{i:3d} '+' '.join(f'{x:04x}' for x in words))
if __name__=='__main__':
    try: main()
    except (OSError,ValueError,struct.error) as e: print(f'error: {e}',file=sys.stderr); sys.exit(1)
