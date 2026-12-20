import socket, time
while True:
    try:
        s = socket.create_connection(("203.0.113.10", 4444), 2); s.send(b"hello"); s.close()
    except Exception: pass
    time.sleep(3)
