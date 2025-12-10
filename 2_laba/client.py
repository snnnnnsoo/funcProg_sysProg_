import asyncio
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog, filedialog
import base64
import os

class ChatClientGUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Асинхронный чат")
        self.root.geometry("600x500")

        self.reader = None
        self.writer = None
        self.name = None
        self.room = None
        self.connected = False

        os.makedirs("downloads", exist_ok=True)

        # Интерфейс
        tk.Label(self.root, text="Имя:").pack()
        self.name_entry = tk.Entry(self.root)
        self.name_entry.pack()

        tk.Label(self.root, text="Комната:").pack()
        self.room_entry = tk.Entry(self.root)
        self.room_entry.pack()

        tk.Button(self.root, text="Подключиться", command=self.start_connection).pack(pady=5)

        self.chat_display = tk.Text(self.root, height=18, state='disabled', wrap='word')
        self.chat_display.pack(padx=10, pady=10, fill=tk.BOTH, expand=True)

        self.message_entry = tk.Entry(self.root)
        self.message_entry.pack(fill=tk.X, padx=10)
        self.message_entry.bind("<Return>", lambda event: self.send_message())

        frame = tk.Frame(self.root)
        frame.pack(pady=5)
        tk.Button(frame, text="Отправить", command=self.send_message).grid(row=0, column=0, padx=5)
        tk.Button(frame, text="Личное сообщение", command=self.send_private_message).grid(row=0, column=1, padx=5)
        tk.Button(frame, text="Отправить файл в комнату", command=self.send_room_file).grid(row=0, column=2, padx=5)
        tk.Button(frame, text="Выйти из комнаты", command=self.leave_room).grid(row=0, column=3, padx=5)
        tk.Button(frame, text="Выход из чата", command=self.quit_chat).grid(row=0, column=4, padx=5)

        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.start_async_loop, daemon=True).start()

    def start_async_loop(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def display_message(self, message):
        self.root.after(0, lambda: self._display_message(message))

    def _display_message(self, message):
        self.chat_display.config(state='normal')
        self.chat_display.insert(tk.END, message + "\n")
        self.chat_display.see(tk.END)
        self.chat_display.config(state='disabled')

    def start_connection(self):
        if self.connected:
            messagebox.showinfo("Инфо", "Вы уже подключены.")
            return
        self.name = self.name_entry.get().strip()
        self.room = self.room_entry.get().strip()
        if not self.name or not self.room:
            messagebox.showerror("Ошибка", "Введите имя и комнату!")
            return
        self.name_entry.config(state='disabled')
        self.room_entry.config(state='disabled')
        asyncio.run_coroutine_threadsafe(self.connect(), self.loop)

    async def connect(self):
        try:
            self.reader, self.writer = await asyncio.open_connection('127.0.0.1', 8890)
            self.writer.write(f"{self.name}\n{self.room}\n".encode())
            await self.writer.drain()
            self.connected = True
            self.display_message(f"✅ Вы вошли в комнату: {self.room}")
            asyncio.run_coroutine_threadsafe(self.receive_messages(), self.loop)
        except Exception as e:
            self.display_message(f"Ошибка подключения: {e}")
            self.enable_fields()

    async def receive_messages(self):
        try:
            while True:
                data = await self.reader.readline()
                if not data:
                    break
                text = data.decode().strip()
                
                if text.startswith("/file") or text.startswith("/roomfile"):
                    parts = text.split(maxsplit=3)
                    if len(parts) == 4:
                        cmd, sender, filename, encoded = parts
                        # Создаем папку downloads, если нет
                        os.makedirs("downloads", exist_ok=True)
                        # Декодируем Base64
                        try:
                            content = base64.b64decode(encoded)
                            path = f"downloads/{filename}"
                            with open(path, "wb") as f:
                                f.write(content)
                            if cmd == "/file":
                                self.display_message(f"📁 Получен файл {filename} от {sender} (сохранён в downloads)")
                            else:
                                self.display_message(f"📁 Файл {filename} от {sender} в комнате сохранён в downloads")
                        except Exception as e:
                            self.display_message(f"⚠ Ошибка при сохранении файла: {e}")
                else:
                    self.display_message(text)
        except Exception as e:
            self.display_message(f"⚠ Ошибка получения: {e}")
        finally:
            self.connected = False
            self.display_message("❌ Соединение закрыто.")
            self.enable_fields()


    def send_message(self):
        if not self.connected:
            messagebox.showwarning("Ошибка", "Сначала подключитесь.")
            return
        msg = self.message_entry.get().strip()
        if msg:
            asyncio.run_coroutine_threadsafe(self.send_message_async(msg), self.loop)
            self.message_entry.delete(0, tk.END)

    async def send_message_async(self, msg):
        try:
            self.writer.write(f"{msg}\n".encode())
            await self.writer.drain()
        except Exception as e:
            self.display_message(f"Ошибка отправки: {e}")

    def send_private_message(self):
        if not self.connected:
            messagebox.showwarning("Ошибка", "Сначала подключитесь.")
            return
        pm_window = tk.Toplevel(self.root)
        pm_window.title("Личное сообщение")
        pm_window.geometry("300x200")

        tk.Label(pm_window, text="Имя получателя:").pack()
        recipient_entry = tk.Entry(pm_window)
        recipient_entry.pack(pady=5)

        tk.Label(pm_window, text="Сообщение:").pack()
        msg_entry = tk.Entry(pm_window)
        msg_entry.pack(pady=5)

        def send_text():
            recipient = recipient_entry.get().strip()
            msg = msg_entry.get().strip()
            if recipient and msg:
                pm = f"/pm {recipient} {msg}"
                asyncio.run_coroutine_threadsafe(self.send_message_async(pm), self.loop)
                self.display_message(f"💬 [Лично {recipient}]: {msg}")
                pm_window.destroy()

        def send_file():
            recipient = recipient_entry.get().strip()
            if not recipient:
                messagebox.showerror("Ошибка", "Введите имя получателя")
                return
            file_path = filedialog.askopenfilename()
            if not file_path:
                return
            with open(file_path, "rb") as f:
                content = f.read()
            encoded = base64.b64encode(content).decode()
            filename = file_path.split("/")[-1]
            file_msg = f"/file {recipient} {filename} {encoded}"
            asyncio.run_coroutine_threadsafe(self.send_message_async(file_msg), self.loop)
            self.display_message(f"📁 Файл {filename} отправлен {recipient}")
            pm_window.destroy()

        tk.Button(pm_window, text="Отправить текст", command=send_text).pack(pady=5)
        tk.Button(pm_window, text="Отправить файл", command=send_file).pack(pady=5)

    def send_room_file(self):
        if not self.connected:
            messagebox.showwarning("Ошибка", "Сначала подключитесь.")
            return
        file_path = filedialog.askopenfilename()
        if not file_path:
            return
        with open(file_path, "rb") as f:
            content = f.read()
        encoded = base64.b64encode(content).decode()
        filename = file_path.split("/")[-1]
        roomfile_msg = f"/roomfile {filename} {encoded}"
        asyncio.run_coroutine_threadsafe(self.send_message_async(roomfile_msg), self.loop)
        self.display_message(f"📁 Файл {filename} отправлен в комнату {self.room}")

    def leave_room(self):
        if not self.connected:
            messagebox.showinfo("Инфо", "Вы не подключены.")
            return
        asyncio.run_coroutine_threadsafe(self.send_message_async("/leave"), self.loop)
        self.display_message(f"🚪 Вы вышли из комнаты {self.room}")
        self.connected = False
        asyncio.run_coroutine_threadsafe(self._close_connection(), self.loop)
        self.enable_fields()

    def enable_fields(self):
        self.root.after(0, lambda: [
            self.name_entry.config(state='normal'),
            self.room_entry.config(state='normal')
        ])

    def quit_chat(self):
        if self.writer and not self.writer.is_closing():
            asyncio.run_coroutine_threadsafe(self._close_connection(), self.loop)
        self.root.quit()

    async def _close_connection(self):
        try:
            if self.writer:
                self.writer.close()
                await self.writer.wait_closed()
        except Exception:
            pass

    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self.quit_chat)
        self.root.mainloop()


if __name__ == "__main__":
    ChatClientGUI().run()
