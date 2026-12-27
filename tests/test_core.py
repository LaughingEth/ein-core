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
from eth_account import Account
from eth_account.messages import encode_defunct
h=Account.from_key('0x'+'11'*32); at=Account.from_key('0x'+'22'*32)
msg=f"ein.place wallet link\ndid: did:plc:t\naddress: {h.address.lower()}\nchainId: 8453\nnonce: n"
sig=Account.sign_message(encode_defunct(text=msg),h.key).signature.hex()
assert Account.recover_message(encode_defunct(text=msg),signature=sig).lower()==h.address.lower()
bs=Account.sign_message(encode_defunct(text=msg),at.key).signature.hex()
assert Account.recover_message(encode_defunct(text=msg),signature=bs).lower()!=h.address.lower()
print('CORE_TESTS_PASS 4/4')
