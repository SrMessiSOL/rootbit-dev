import ctypes, os, sys
lib = ctypes.CDLL(None, use_errno=True)
def require(ok):
    if not ok:
        raise SystemExit("isolation failed")
require(lib.prctl(38,1,0,0,0)==0)
for i in range(64):
    if lib.prctl(23,i,0,0,0)==1:
        require(lib.prctl(24,i,0,0,0)==0)
hdr=(ctypes.c_uint32*2)(0x20080522,0)
caps=(ctypes.c_uint32*6)()
require(lib.capset(hdr,caps)==0 and lib.capget(hdr,caps)==0 and not any(caps))
require(os.statvfs('/').f_flag & os.ST_RDONLY and not os.path.exists('/proc'))
os.execve('/usr/bin/python3.10',['/usr/bin/python3.10','-ISB',*sys.argv[1:]],{})
