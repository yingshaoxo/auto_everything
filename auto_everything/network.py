import ipaddress
from pathlib import Path
import os
import http.client as httplib
from urllib import request
import json
import socket

from auto_everything.disk import Disk
from auto_everything.base import Terminal, OS

t = Terminal(debug=False)
os_ = OS()
disk = Disk()


class UDP_Server:
    def __init__(self, host="0.0.0.0", port=19898):
        self.host = host
        self.port = port
        self.socket_object = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket_object.bind((self.host, self.port))
    
    def receive(self, length=1024):
        data, address = self.socket_object.recvfrom(length)
        return data, address

    def send(self, address, data):
        # after receive, you can send back
        self.socket_object.sendto(data, address)

    def close(self):
        self.socket_object.close()


class UDP_Client:
    def __init__(self, host="127.0.0.1", port=6998):
        self.socket_object = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, host, port, data):
        self.socket_object.sendto(data, (host, port))

    def receive(self, length=1024):
        # after send, you can receive data from server
        return self.socket_object.recvfrom(length)

    def close(self):
        self.socket_object.close()


class Network:
    """
    I use this module to handle network stuff.
    """

    def __init__(self):
        pass

    def ip_port_forward(self, from_ip_port, to_ip_port):
        """
        from_ip_port: string
            It is something like this: 127.0.0.1:2222
        to_ip_port: string
            It is something like this: 127.0.0.1:22

        After you excute this function, you can use `ssh root@127.0.0.1 -p 2222` to connect 22 port
        """
        import socket
        import threading

        def handle(buffer, direction, src_address, src_port, dst_address, dst_port):
            '''
            intercept the data flows between local port and the target port
            '''
            # if direction:
            #     print(f"{src_address, src_port} -> {dst_address, dst_port} {len(buffer)} bytes")
            # else:
            #     print(f"{src_address, src_port} <- {dst_address, dst_port} {len(buffer)} bytes")
            return buffer

        def transfer(src, dst, direction):
            src_address, src_port = src.getsockname()
            dst_address, dst_port = dst.getsockname()
            while True:
                try:
                    buffer = src.recv(4096)
                    if len(buffer) > 0:
                        dst.send(handle(buffer, direction, src_address, src_port, dst_address, dst_port))
                except Exception as e:
                    print("error: ", repr(e))
                    break
            # logging.warning(f"Closing connect {src_address, src_port}! ")
            src.close()
            # logging.warning(f"Closing connect {dst_address, dst_port}! ")
            dst.close()

        def server(local_host, local_port, remote_host, remote_port):
            server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server_socket.bind((local_host, local_port))
            server_socket.listen(0x40)
            # logging.info(f"Server started {local_host, local_port}")
            # logging.info(f"Connect to {local_host, local_port} to get the content of {remote_host, remote_port}")
            while True:
                src_socket, src_address = server_socket.accept()
                # logging.info(f"[Establishing] {src_address} -> {local_host, local_port} -> ? -> {remote_host, remote_port}")
                try:
                    dst_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    dst_socket.connect((remote_host, remote_port))
                    # logging.info(f"[OK] {src_address} -> {local_host, local_port} -> {dst_socket.getsockname()} -> {remote_host, remote_port}")
                    s = threading.Thread(target=transfer, args=(dst_socket, src_socket, False))
                    r = threading.Thread(target=transfer, args=(src_socket, dst_socket, True))
                    s.start()
                    r.start()
                except Exception as e:
                    # logging.error(repr(e))
                    print("error: ", repr(e))

        from_ = from_ip_port.split(":")
        to_ = to_ip_port.split(":")
        server(local_host=from_[0], local_port=int(from_[1]), remote_host=to_[0], remote_port=int(to_[1]))

    def _ip_port_forward_by_using_a_socket_file(self, socket_file_path, to_ip_port):
        """
        socket_file_path: string
            a socket file like /tmp/message.socket
        to_ip_port: string
            It is something like this: 127.0.0.1:22

        It is normally used to read wire socket from usb line, like '/dev/usb0'. 
        But you can also use it twice to forward data between two isolated container where file sharing is possible.
        """
        import socket
        import threading
        import os

        if (os.path.exists(socket_file_path)):
            os.remove(socket_file_path)

        def handle(buffer, direction, src_address, src_port, dst_address, dst_port):
            '''
            intercept the data flows between local port and the target port
            '''
            return buffer

        def transfer(src, dst, direction):
            error = None
            try:
                src_address, src_port = src.getsockname()
                dst_address, dst_port = dst.getsockname()
            except Exception as e:
                error = True
                print(e)
            while True:
                try:
                    buffer = src.recv(4096)
                    if len(buffer) > 0:
                        if error == True:
                            dst.send(buffer)
                        else:
                            dst.send(handle(buffer, direction, src_address, src_port, dst_address, dst_port)) #type: ignore
                except Exception as e:
                    print("error: ", repr(e))
                    break
            src.close()
            dst.close()

        def server(socket_file_path, remote_host, remote_port):
            server_socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server_socket.bind(socket_file_path)
            server_socket.listen(0x40)
            while True:
                src_socket, src_address = server_socket.accept()
                try:
                    dst_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    dst_socket.connect((remote_host, remote_port))
                    s = threading.Thread(target=transfer, args=(dst_socket, src_socket, False))
                    r = threading.Thread(target=transfer, args=(src_socket, dst_socket, True))
                    s.start()
                    r.start()
                except Exception as e:
                    print("error: ", repr(e))

        to_ = to_ip_port.split(":")
        server(socket_file_path=socket_file_path, remote_host=to_[0], remote_port=int(to_[1]))

    def available(self, timeout = 1):
        conn = httplib.HTTPConnection("www.google.com", timeout=timeout)
        try:
            conn.request("HEAD", "/")
            conn.close()
            return True
        except:
            conn.close()
            return False

    def download(self, url, target, size = "0B"):
        """
        Download a file from internet.

        Parameters
        ----------
        url: string
            the download link of a file
        target: string
            the local disk file path where the file would be saved to
        size: string
            do a simple check for the file. like '12KB' or '20MB'

        Returns
        -------
        bool
            return `false` if the specified size less than the file we downloaded
        """
        target_path_object = Path(target).expanduser().absolute()

        target = str(target_path_object)
        downloaded_file_path, headers = request.urlretrieve(url, disk.get_file_name(target))
        disk.delete_a_file(target)
        os.rename(disk.join_paths(downloaded_file_path), target)
        # t.run(f"wget {url} -O {target}")

        number = int("".join([i for i in list(size) if i.isdigit()]))
        unit = size.replace(str(number), "")
        assert unit in [
            "B",
            "KB",
            "MB",
        ], "number={number}, unit={unit}\nsize error, it should be 700B, 5KB, 40MB and so on.".format(number=number, unit=unit)
        the_file_size = disk.get_file_size(target, unit)
        if the_file_size != None and the_file_size > number:
            return True
        else:
            return False

    def get_mail_exchanger_record_by_using_base_domain_url(self, url):
        """
        Get mx record list by using a base domain.

        Parameters
        ----------
        url: string
            something like `gmail.com`

        Returns
        -------
        tuple(list[str], list[str])
            one is the record list without base domain, another one is the record list with base domain
        """
        url = url.removeprefix("http://")
        url = url.removeprefix("https://")
        url = url.removesuffix("/")
        result = t.run_command("dig {url} mx +short".format(url=url))
        result_list1 = [one.split(" ")[1] for one in result.strip().split("\n") if one.strip() != ""]
        result_list2 = [one.split(" ")[1]+url for one in result.strip().split("\n") if one.strip() != ""]
        return result_list1, result_list2

    def get_domain_to_ip_record_by_using_domain_url(self, url):
        """
        Get IP address list by using a domain url.

        Parameters
        ----------
        url: string
            something like `alt4.gmail-smtp-in.l.google.com.`

        Returns
        -------
        list[string]
        """
        url = url.removeprefix("http://")
        url = url.removeprefix("https://")
        url = url.removesuffix("/")
        result = t.run_command("dig {url} a +short".format(url=url))
        return [one.strip() for one in result.strip().split("\n") if one.strip() != ""]

    def get_text_record_by_using_domain_url(self, url):
        """
        Get text record list by using a domain url.

        Parameters
        ----------
        url: string
            something like `gmail.com`

        Returns
        -------
        list[string]
        """
        url = url.removeprefix("http://")
        url = url.removeprefix("https://")
        url = url.removesuffix("/")
        result = t.run_command("dig {url} txt +short".format(url=url))
        return [one.strip('" \n') for one in result.strip().split("\n") if one.strip('" \n') != ""]

    def check_if_an_ip_in_an_ip_network(self, ip, ip_network):
        """
        check_if_an_ip_in_an_ip_network

        Parameters
        ----------
        ip: string
            something like `127.0.0.1`
        ip_network: string
            something like `127.0.0.0/24`

        Returns
        -------
        bool
        """
        an_address = ipaddress.ip_address(ip)
        a_network = ipaddress.ip_network(ip_network)
        return an_address in a_network

    def send_a_get_request(self, url, headers=None, return_bytes=False):
        a_request = request.Request(url, method="GET")
        if headers != None:
            for key, value in headers.items():
                a_request.add_header(key, value)
        r_ = request.urlopen(a_request)
        content = r_.read()
        if return_bytes == True:
            return content
        else:
            return content.decode("utf-8", errors="ignore")

    def send_a_post(self, url, data, headers=None):
        a_request = request.Request(url, method="POST")
        a_request.add_header('Content-Type', 'application/json')
        if headers != None:
            for key, value in headers.items():
                a_request.add_header(key, value)
        data = json.dumps(data, indent=4)
        data = data.encode("utf-8", errors="ignore")
        r_ = request.urlopen(a_request, data=data)
        content = r_.read().decode("utf-8", errors="ignore")
        return content


if __name__ == "__main__":
    network = Network()
    # result = net.download(
    #     "https://github.com/yingshaoxo/My-books/raw/master/Tools.py",
    #     "~/.auto_everything/hi.txt",
    # )
    # print(result)

    # text_info = net.get_text_record_by_using_domain_url("https://gmail.com/")
    # print(text_info)

    #network.ip_port_forward("127.0.0.1:9998", "127.0.0.1:5551")
    print(network.send_a_post(url="http://127.0.0.1:1212/seed", data={"1":"1"}, headers={"hi": "you"}))
