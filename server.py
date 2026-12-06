import os
import socket
import threading
import time
import urllib.request
from config import WEATHER_API_URL

class ChatServer:
    def __init__(self, host, port, log_callback):
        self.host = host
        self.port = port
        self.log = log_callback
        self.running = False

        self.tcp_sock = None
        self.udp_sock = None
        self.smtp_sock = None
        self.ftp_sock = None
        self.clients = {}
        self.clients_lock = threading.Lock()

        self.online_users = {}
        self.online_lock = threading.Lock()

    def start(self):
        self.running = True
        try:
            self.tcp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.tcp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.tcp_sock.bind((self.host, self.port))
            self.tcp_sock.listen(10)

            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.udp_sock.bind((self.host, self.port))

            threading.Thread(target=self._accept_tcp, daemon=True).start()
            threading.Thread(target=self._listen_udp, daemon=True).start()
            threading.Thread(target=self._cleanup_online_users, daemon=True).start()
            threading.Thread(target=self._run_local_smtp, daemon=True).start()
            threading.Thread(target=self._run_local_ftp, daemon=True).start()

            self.log(f"[Сервер] Запущен на порту {self.port} (TCP + UDP)")
            return True
        except Exception as e:
            self.log(f"[Сервер] Ошибка запуска: {e}")
            self.stop()
            return False

    def stop(self):
        self.running = False
        with self.clients_lock:
            for conn in list(self.clients.keys()):
                try:
                    conn.close()
                except Exception:
                    pass
            self.clients.clear()

        for sock in (self.tcp_sock, self.udp_sock, self.smtp_sock, self.ftp_sock):
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass
        self.log("[Сервер] Остановлен.")

    def _accept_tcp(self):
        while self.running:
            try:
                conn, addr = self.tcp_sock.accept()
                with self.clients_lock:
                    self.clients[conn] = addr
                threading.Thread(target=self._handle_tcp_client, args=(conn,), daemon=True).start()
            except OSError:
                break

    def _handle_tcp_client(self, conn):
        try:
            while self.running:
                data = conn.recv(4096)
                if not data:
                    break
                msg = data.decode("utf-8", errors="replace").strip()

                if msg.endswith(": /bot"):
                    self.broadcast(msg)
                    bot_reply = self._fetch_weather_bot()
                    self.broadcast(bot_reply)
                else:
                    self.broadcast(msg)
        except Exception:
            pass
        finally:
            with self.clients_lock:
                self.clients.pop(conn, None)
            try:
                conn.close()
            except Exception:
                pass

    def _fetch_weather_bot(self):
        try:
            url = WEATHER_API_URL.rstrip("/") + "/Barnaul?format=3&lang=ru"
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "curl/7.68.0"}
            )
            with urllib.request.urlopen(req, timeout=5) as response:
                weather_text = response.read().decode("utf-8").strip()
                return f"Бот: {weather_text}"
        except Exception as e:
            return f"Бот: Ошибка HTTP-запроса ({e})."

    def broadcast(self, message):
        data = (message + "\n").encode("utf-8")
        with self.clients_lock:
            for conn in list(self.clients.keys()):
                try:
                    conn.sendall(data)
                except Exception:
                    self.clients.pop(conn, None)

    def _listen_udp(self):
        while self.running:
            try:
                data, addr = self.udp_sock.recvfrom(1024)
                text = data.decode("utf-8", errors="replace").strip()

                if text == "PING":
                    self.udp_sock.sendto(b"PONG", addr)
                elif text.startswith("ALIVE:"):
                    nick = text.split(":", 1)[1].strip()
                    if nick:
                        with self.online_lock:
                            self.online_users[nick] = time.time()
            except OSError:
                break

    def _cleanup_online_users(self):
        while self.running:
            time.sleep(3)
            now = time.time()
            with self.online_lock:
                expired = [u for u, t in self.online_users.items() if now - t > 12]
                for u in expired:
                    del self.online_users[u]
                active_list = list(self.online_users.keys())

            self.broadcast(f"__ONLINE__:{','.join(active_list)}")

    def _run_local_smtp(self):
        try:
            self.smtp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.smtp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.smtp_sock.bind(("127.0.0.1", 1025))
            self.smtp_sock.listen(5)
            while self.running:
                conn, _ = self.smtp_sock.accept()
                threading.Thread(target=self._handle_smtp_conn, args=(conn,), daemon=True).start()
        except Exception:
            pass

    def _handle_smtp_conn(self, conn):
        try:
            conn.sendall(b"220 localhost SMTP Ready\r\n")
            data_mode = False
            buffer = ""
            while self.running:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                text = chunk.decode("utf-8", errors="replace")
                if not data_mode:
                    cmd = text.strip().upper()
                    if cmd.startswith(("EHLO", "HELO", "MAIL FROM", "RCPT TO")):
                        conn.sendall(b"250 OK\r\n")
                    elif cmd == "DATA":
                        data_mode = True
                        buffer = ""
                        conn.sendall(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                    elif cmd == "QUIT":
                        conn.sendall(b"221 Bye\r\n")
                        break
                else:
                    buffer += text
                    if "\r\n.\r\n" in buffer or buffer.endswith(".\r\n"):
                        conn.sendall(b"250 Message accepted\r\n")
                        data_mode = False
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _run_local_ftp(self):
        try:
            os.makedirs("ftp_files", exist_ok=True)
            self.ftp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.ftp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.ftp_sock.bind(("127.0.0.1", 2121))
            self.ftp_sock.listen(5)
            while self.running:
                conn, _ = self.ftp_sock.accept()
                threading.Thread(target=self._handle_ftp_conn, args=(conn,), daemon=True).start()
        except Exception:
            pass

    def _handle_ftp_conn(self, conn):
        pasv_sock = None
        try:
            conn.sendall(b"220 Local FTP Server Ready\r\n")
            while self.running:
                line = conn.recv(1024).decode("utf-8", errors="replace").strip()
                if not line:
                    break
                cmd = line.split(" ")[0].upper()
                arg = line[len(cmd):].strip()

                if cmd == "USER":
                    conn.sendall(b"331 Password required\r\n")
                elif cmd == "PASS":
                    conn.sendall(b"230 Logged in\r\n")
                elif cmd == "TYPE":
                    conn.sendall(b"200 Type set\r\n")
                elif cmd == "PASV":
                    pasv_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    pasv_sock.bind(("127.0.0.1", 0))
                    pasv_sock.listen(1)
                    port = pasv_sock.getsockname()[1]
                    p1, p2 = port // 256, port % 256
                    conn.sendall(f"227 Entering Passive Mode (127,0,0,1,{p1},{p2})\r\n".encode("utf-8"))
                elif cmd == "STOR" and pasv_sock:
                    conn.sendall(b"150 Opening data connection\r\n")
                    data_conn, _ = pasv_sock.accept()
                    filepath = os.path.join("ftp_files", os.path.basename(arg))
                    with open(filepath, "wb") as f:
                        while True:
                            chunk = data_conn.recv(4096)
                            if not chunk:
                                break
                            f.write(chunk)
                    data_conn.close()
                    pasv_sock.close()
                    pasv_sock = None
                    conn.sendall(b"226 Transfer complete\r\n")
                elif cmd == "QUIT":
                    conn.sendall(b"221 Goodbye\r\n")
                    break
                else:
                    conn.sendall(b"200 OK\r\n")
        except Exception:
            pass
        finally:
            if pasv_sock:
                try:
                    pasv_sock.close()
                except Exception:
                    pass
            try:
                conn.close()
            except Exception:
                pass
