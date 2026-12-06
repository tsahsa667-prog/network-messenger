import tkinter as tk
from tkinter import ttk, scrolledtext, filedialog, messagebox, simpledialog
import socket
import threading
import time
import ftplib
import smtplib
from email.message import EmailMessage

from server import ChatServer
from config import FTP_HOST, FTP_PORT, FTP_USER, FTP_PASS, SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, SMTP_FROM

class MessengerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Сетевой мессенджер")
        self.root.geometry("850x620")
        self.root.minsize(750, 500)

        self.server = None
        self.tcp_client = None
        self.udp_client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.connected = False
        self.current_ip = ""
        self.current_port = 5000
        self.nick = ""

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self):
        srv_frame = ttk.LabelFrame(self.root, text="1. Создать свой сервер (опционально)", padding=5)
        srv_frame.pack(side="top", fill="x", padx=10, pady=3)

        ttk.Label(srv_frame, text="Порт:").pack(side="left", padx=5)
        self.srv_port_var = tk.StringVar(value="5000")
        ttk.Entry(srv_frame, textvariable=self.srv_port_var, width=8).pack(side="left", padx=5)

        self.btn_start_srv = ttk.Button(srv_frame, text="Запустить сервер", command=self.start_server)
        self.btn_start_srv.pack(side="left", padx=5)

        self.btn_stop_srv = ttk.Button(srv_frame, text="Остановить сервер", command=self.stop_server, state="disabled")
        self.btn_stop_srv.pack(side="left", padx=5)

        conn_frame = ttk.LabelFrame(self.root, text="2. Подключение клиента к чату", padding=5)
        conn_frame.pack(side="top", fill="x", padx=10, pady=3)

        ttk.Label(conn_frame, text="Ник:").pack(side="left", padx=3)
        self.nick_var = tk.StringVar(value="Student1")
        ttk.Entry(conn_frame, textvariable=self.nick_var, width=12).pack(side="left", padx=3)

        ttk.Label(conn_frame, text="IP:").pack(side="left", padx=3)
        self.ip_var = tk.StringVar(value="127.0.0.1")
        ttk.Entry(conn_frame, textvariable=self.ip_var, width=14).pack(side="left", padx=3)

        ttk.Label(conn_frame, text="Порт:").pack(side="left", padx=3)
        self.port_var = tk.StringVar(value="5000")
        ttk.Entry(conn_frame, textvariable=self.port_var, width=6).pack(side="left", padx=3)

        self.btn_connect = ttk.Button(conn_frame, text="Подключиться", command=self.connect_to_server)
        self.btn_connect.pack(side="left", padx=4)

        self.btn_disconnect = ttk.Button(conn_frame, text="Отключиться", command=self.disconnect, state="disabled")
        self.btn_disconnect.pack(side="left", padx=4)

        self.status_label = ttk.Label(conn_frame, text="● Отключен", foreground="red", font=("Arial", 10, "bold"))
        self.status_label.pack(side="right", padx=8)

        input_frame = ttk.LabelFrame(self.root, text="Новое сообщение", padding=5)
        input_frame.pack(side="bottom", fill="x", padx=10, pady=(2, 8))

        self.msg_var = tk.StringVar()
        self.msg_entry = ttk.Entry(input_frame, textvariable=self.msg_var, font=("Arial", 11))
        self.msg_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.msg_entry.bind("<Return>", lambda e: self.send_message())

        self.btn_send = ttk.Button(input_frame, text="Отправить", command=self.send_message)
        self.btn_send.pack(side="right")

        tools_frame = ttk.Frame(self.root)
        tools_frame.pack(side="bottom", fill="x", padx=10, pady=2)

        ttk.Button(tools_frame, text="Пинг (/ping)", command=lambda: self.send_command("/ping")).pack(side="left", padx=3)
        ttk.Button(tools_frame, text="Погода HTTP (/bot)", command=lambda: self.send_command("/bot")).pack(side="left", padx=3)
        ttk.Button(tools_frame, text="Файл FTP (/upload)", command=lambda: self.send_command("/upload")).pack(side="left", padx=3)
        ttk.Button(tools_frame, text="История SMTP (/save)", command=lambda: self.send_command("/save")).pack(side="left", padx=3)

        main_frame = ttk.Frame(self.root)
        main_frame.pack(side="top", fill="both", expand=True, padx=10, pady=3)

        chat_frame = ttk.LabelFrame(main_frame, text="Область отображения сообщений", padding=5)
        chat_frame.pack(side="left", fill="both", expand=True)

        self.chat_area = scrolledtext.ScrolledText(chat_frame, height=10, state="disabled", wrap="word", font=("Arial", 10))
        self.chat_area.pack(fill="both", expand=True)

        online_frame = ttk.LabelFrame(main_frame, text="Онлайн (UDP)", width=170, padding=5)
        online_frame.pack(side="right", fill="y", padx=(5, 0))
        online_frame.pack_propagate(False)

        self.online_listbox = tk.Listbox(online_frame, font=("Arial", 10))
        self.online_listbox.pack(fill="both", expand=True)

    def append_chat(self, text):
        def _update():
            self.chat_area.configure(state="normal")
            self.chat_area.insert("end", text + "\n")
            self.chat_area.see("end")
            self.chat_area.configure(state="disabled")
        self.root.after(0, _update)

    def update_online_list(self, users):
        def _update():
            self.online_listbox.delete(0, "end")
            for u in users:
                if u:
                    self.online_listbox.insert("end", f"🟢 {u}")
        self.root.after(0, _update)
    def start_server(self):
        try:
            port = int(self.srv_port_var.get())
        except ValueError:
            messagebox.showerror("Ошибка", "Порт должен быть числом!")
            return

        self.server = ChatServer("0.0.0.0", port, self.append_chat)
        if self.server.start():
            self.btn_start_srv.configure(state="disabled")
            self.btn_stop_srv.configure(state="normal")
            self.ip_var.set("127.0.0.1")
            self.port_var.set(str(port))

    def stop_server(self):
        if self.server:
            self.server.stop()
            self.server = None
        self.btn_start_srv.configure(state="normal")
        self.btn_stop_srv.configure(state="disabled")

    def connect_to_server(self):
        nick = self.nick_var.get().strip()
        ip = self.ip_var.get().strip()
        if not nick or not ip:
            messagebox.showwarning("Внимание", "Введите ник и IP сервера!")
            return
        try:
            port = int(self.port_var.get())
        except ValueError:
            messagebox.showerror("Ошибка", "Порт должен быть числом!")
            return

        try:
            self.tcp_client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.tcp_client.settimeout(4.0)
            self.tcp_client.connect((ip, port))
            self.tcp_client.settimeout(None)

            self.connected = True
            self.nick = nick
            self.current_ip = ip
            self.current_port = port

            self.status_label.configure(text="● Подключен", foreground="green")
            self.btn_connect.configure(state="disabled")
            self.btn_disconnect.configure(state="normal")

            self.tcp_client.sendall(f"[Система]: {self.nick} вошел в чат".encode("utf-8"))

            threading.Thread(target=self._receive_loop, daemon=True).start()
            threading.Thread(target=self._udp_alive_loop, daemon=True).start()
        except Exception as e:
            messagebox.showerror("Ошибка подключения", f"Не удалось подключиться к {ip}:{port}\n{e}")

    def disconnect(self):
        if self.connected:
            self.connected = False
            try:
                self.tcp_client.sendall(f"[Система]: {self.nick} покинул чат".encode("utf-8"))
                self.tcp_client.close()
            except Exception:
                pass
        self.status_label.configure(text="● Отключен", foreground="red")
        self.btn_connect.configure(state="normal")
        self.btn_disconnect.configure(state="disabled")
        self.update_online_list([])

    def _receive_loop(self):
        buffer = ""
        while self.connected:
            try:
                data = self.tcp_client.recv(4096)
                if not data:
                    self.append_chat("[Система]: Сервер закрыл соединение.")
                    self.root.after(0, self.disconnect)
                    break
                buffer += data.decode("utf-8", errors="replace")
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    if line.startswith("__ONLINE__:"):
                        users = line.split(":", 1)[1].split(",")
                        self.update_online_list(users)
                    else:
                        self.append_chat(line)
            except Exception:
                if self.connected:
                    self.append_chat("[Система]: Связь с сервером потеряна.")
                    self.root.after(0, self.disconnect)
                break

    def _udp_alive_loop(self):
        while self.connected:
            try:
                msg = f"ALIVE:{self.nick}".encode("utf-8")
                self.udp_client.sendto(msg, (self.current_ip, self.current_port))
            except Exception:
                pass
            time.sleep(5)

    def send_command(self, cmd):
        self.msg_var.set(cmd)
        self.send_message()

    def send_message(self):
        text = self.msg_var.get().strip()
        if not text:
            return
        self.msg_var.set("")

        if not self.connected:
            self.append_chat("[Ошибка]: Сначала подключитесь к серверу!")
            return

        if text.lower() == "/ping":
            threading.Thread(target=self._handle_ping, daemon=True).start()
            return

        if text.lower() == "/upload":
            self._handle_ftp_upload()
            return

        if text.lower() == "/save":
            self._handle_smtp_save()
            return

        try:
            self.tcp_client.sendall(f"{self.nick}: {text}".encode("utf-8"))
        except Exception as e:
            self.append_chat(f"[Ошибка отправки]: {e}")

    def _handle_ping(self):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(2.0)
            start_time = time.perf_counter()
            sock.sendto(b"PING", (self.current_ip, self.current_port))
            data, _ = sock.recvfrom(1024)
            elapsed_ms = (time.perf_counter() - start_time) * 1000
            if data == b"PONG":
                self.append_chat(f"Система: Ответ получен. Пинг: {elapsed_ms:.1f} мс.")
        except socket.timeout:
            self.append_chat("Система: Превышено время ожидания UDP (сервер не отвечает).")
        except Exception as e:
            self.append_chat(f"Система: Ошибка UDP ping: {e}")

    def _handle_ftp_upload(self):
        filepath = filedialog.askopenfilename(title="Выберите файл для загрузки на FTP")
        if not filepath:
            return
        filename = filepath.replace("\\", "/").split("/")[-1]

        def _worker():
            try:
                ftp = ftplib.FTP()
                ftp.connect(FTP_HOST, FTP_PORT, timeout=5)
                ftp.login(FTP_USER, FTP_PASS)
                with open(filepath, "rb") as f:
                    ftp.storbinary(f"STOR {filename}", f)
                ftp.quit()

                self.tcp_client.sendall(f"{self.nick}: загрузил файл {filename}".encode("utf-8"))
                self.tcp_client.sendall("Система: Файл успешно передан на FTP-сервер.".encode("utf-8"))
            except Exception as e:
                self.append_chat(f"[Ошибка FTP]: {e}")

        threading.Thread(target=_worker, daemon=True).start()

    def _handle_smtp_save(self):
        recipient = simpledialog.askstring("Отправка истории (SMTP)", "Введите Email получателя:", parent=self.root)
        if not recipient:
            return
        history_text = self.chat_area.get("1.0", "end").strip()

        def _worker():
            try:
                msg = EmailMessage()
                msg["Subject"] = f"История чата от {self.nick}"
                msg["From"] = SMTP_FROM
                msg["To"] = recipient
                msg.set_content(history_text)

                with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=5) as server:
                    if SMTP_USER and SMTP_PASS:
                        server.starttls()
                        server.login(SMTP_USER, SMTP_PASS)
                    server.send_message(msg)

                self.append_chat(f"Система: История переписки успешно отправлена на {recipient}.")
            except Exception as e:
                self.append_chat(f"[Ошибка SMTP]: {e}")

        threading.Thread(target=_worker, daemon=True).start()

    def on_close(self):
        self.disconnect()
        self.stop_server()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = MessengerApp(root)
    root.mainloop()
