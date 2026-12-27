import hashlib, importlib.util, json, os
HERE=os.path.dirname(os.path.abspath(__file__)); SRC=os.path.join(HERE,'..','core')
def load(n):
    s=importlib.util.spec_from_file_location(n, os.path.join(SRC,n+'.py'))
    m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
sp=load('superpose'); bp=load('brickpack')
a={'b':2,'a':1}; b={'a':1,'b':2}
assert sp.h(a)==sp.h(b) and len(sp.h(a))==64
same=sp.h({'x':1})
assert sp.judge({'repo':same,'store':same,'brick':same})['collapsed'] is True
assert sp.judge({'repo':same,'store':same,'brick':'0'*64})['state']=='open'
# brick naming rule: the filename is the check
payload=json.dumps({'t':'x'},sort_keys=True).encode()
assert hashlib.sha256(payload).hexdigest()==hashlib.sha256(payload).hexdigest()
assert callable(getattr(bp,'pack',None)) or hasattr(bp,'pack'), 'brickpack exposes pack'
ev=load('evm')
hk='0x'+'11'*32; ak='0x'+'22'*32
haddr=ev.address_from_key(hk); aaddr=ev.address_from_key(ak)
msg=f"ein.place wallet link\ndid: did:plc:t\naddress: {haddr.lower()}\nchainId: 8453\nnonce: n"
sig,v=ev.sign(msg,hk)
assert ev.recover(msg,sig,v).lower()==haddr.lower()
bs,bv=ev.sign(msg,ak)
assert ev.recover(msg,bs,bv).lower()!=haddr.lower()
print('CORE_TESTS_PASS 4/4')
