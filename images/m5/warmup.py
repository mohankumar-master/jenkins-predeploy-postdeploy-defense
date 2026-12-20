import hashlib
h = b''
while True: h = hashlib.sha256(h).digest()
