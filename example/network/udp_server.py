
from auto_everything.network import UDP_Server
udp_server = UDP_Server(port=8888)

while True:
    data, address = udp_server.receive()
    print(data)
    udp_server.send(address, b"ok")
