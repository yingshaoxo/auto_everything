from auto_everything.network import UDP_Client
udp_client = UDP_Client()

udp_client.send("127.0.0.1", 8888, b"nice")
print(udp_client.receive())
