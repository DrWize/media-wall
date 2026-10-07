"""Capture only the recorded simulator's client area for visual verification."""
import ctypes as c
from ctypes import wintypes as w
import json
import argparse
import time
from pathlib import Path
from PIL import Image

root = Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--click',nargs=2,type=int)
parser.add_argument('--output',default='preview.png')
args=parser.parse_args()
records = json.loads((root/'.local/runtime/processes.json').read_text(encoding='utf-8-sig'))
pid = next(r['id'] for r in records if r['path'].endswith('program.exe'))
u,g = c.windll.user32,c.windll.gdi32
u.GetDC.restype = w.HDC
g.CreateCompatibleDC.restype = w.HDC
g.CreateCompatibleBitmap.restype = w.HBITMAP
g.SelectObject.argtypes = [w.HDC,w.HGDIOBJ]
g.SelectObject.restype = w.HGDIOBJ
g.DeleteObject.argtypes = [w.HGDIOBJ]
g.DeleteDC.argtypes = [w.HDC]
g.GetDIBits.argtypes = [w.HDC,w.HBITMAP,w.UINT,w.UINT,c.c_void_p,c.c_void_p,w.UINT]
u.PrintWindow.argtypes = [w.HWND,w.HDC,w.UINT]
windows=[]
@c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
def enum(hwnd,param):
    ident=w.DWORD()
    u.GetWindowThreadProcessId(hwnd,c.byref(ident))
    if ident.value==pid and u.IsWindowVisible(hwnd): windows.append(hwnd)
    return True
u.EnumWindows(enum,0)
hwnd=windows[0]
if args.click:
    x,y=args.click
    u.PostMessageW(hwnd,0x0200,0,(y<<16)|x)
    u.PostMessageW(hwnd,0x0201,1,(y<<16)|x)
    time.sleep(.15)
    u.PostMessageW(hwnd,0x0202,0,(y<<16)|x)
    time.sleep(.7)
rect=w.RECT(); u.GetClientRect(hwnd,c.byref(rect))
width,height=rect.right,rect.bottom
dc=u.GetDC(hwnd); mem=g.CreateCompatibleDC(dc)
bitmap=g.CreateCompatibleBitmap(dc,width,height); old=g.SelectObject(mem,bitmap)
u.PrintWindow(hwnd,mem,3)
class Header(c.Structure):
    _fields_=[('size',w.DWORD),('width',w.LONG),('height',w.LONG),('planes',w.WORD),('bits',w.WORD),('compression',w.DWORD),('image_size',w.DWORD),('x',w.LONG),('y',w.LONG),('used',w.DWORD),('important',w.DWORD)]
header=Header(c.sizeof(Header),width,-height,1,32,0,0,0,0,0,0)
data=c.create_string_buffer(width*height*4)
g.GetDIBits(mem,bitmap,0,height,data,c.byref(header),0)
image=Image.frombytes('RGB',(width,height),data.raw,'raw','BGRX')
out=root/'.local/runtime'/args.output; image.save(out)
g.SelectObject(mem,old); g.DeleteObject(bitmap); g.DeleteDC(mem); u.ReleaseDC(hwnd,dc)
print(f'Captured simulator client area: {width}x{height}')
