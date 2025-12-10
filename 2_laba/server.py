import asyncio
import base64
from collections import defaultdict

class ChatServer:
    def __init__(self):
        self.rooms = defaultdict(list)  # комната -> список клиентов
        self.client_names = {}          # writer -> имя пользователя
        self.message_queue = asyncio.Queue()

    async def handle_client(self, reader, writer):
        try:
            name_data = await reader.readline()
            if not name_data:
                return
            name = name_data.decode().strip()
            self.client_names[writer] = name

            room_data = await reader.readline()
            if not room_data:
                return
            room = room_data.decode().strip()
            self.rooms[room].append(writer)

            await self.broadcast(f"🔵 {name} присоединился к комнате {room}", room, writer)
            print(f"{name} подключился к {room}")

            while True:
                data = await reader.readline()
                if not data:
                    break
                message = data.decode().strip()

                if message == "/leave":
                    await self.leave_room(writer, room)
                    break
                elif message.startswith("/pm"):
                    _, recipient, *msg = message.split()
                    msg = " ".join(msg)
                    await self.send_private_message(name, recipient, msg)
                elif message.startswith("/file"):
                    # Личное отправление файла
                    parts = message.split(maxsplit=3)
                    if len(parts) == 4:
                        _, recipient, filename, encoded = parts
                        await self.send_file_message(name, recipient, filename, encoded)
                elif message.startswith("/roomfile"):
                    # Отправка файла в комнату
                    parts = message.split(maxsplit=2)
                    if len(parts) == 3:
                        _, filename, encoded = parts
                        await self.send_room_file(name, room, filename, encoded, writer)
                else:
                    await self.message_queue.put((name, room, message))

        except Exception as e:
            print(f"Ошибка клиента {self.client_names.get(writer, 'неизвестный')}: {e}")
        finally:
            await self.disconnect_client(writer)

    async def leave_room(self, writer, room):
        name = self.client_names.get(writer, "неизвестный")
        if room in self.rooms and writer in self.rooms[room]:
            self.rooms[room].remove(writer)
            await self.broadcast(f"🚪 {name} покинул комнату {room}", room)
            print(f"{name} вышел из {room}")

    async def broadcast(self, message, room, sender=None):
        if room in self.rooms:
            for client in self.rooms[room]:
                if client != sender and not client.is_closing():
                    try:
                        client.write(f"{message}\n".encode())
                        await client.drain()
                    except Exception as e:
                        print(f"Ошибка отправки клиенту: {e}")

    async def send_private_message(self, sender, recipient, message):
        recipient_writer = None
        for w, name in self.client_names.items():
            if name == recipient:
                recipient_writer = w
                break
        if recipient_writer and not recipient_writer.is_closing():
            try:
                recipient_writer.write(f"💌 [Лично от {sender}]: {message}\n".encode())
                await recipient_writer.drain()
            except Exception as e:
                print(f"Ошибка при отправке личного сообщения: {e}")

    async def send_file_message(self, sender, recipient, filename, encoded):
        recipient_writer = None
        for w, name in self.client_names.items():
            if name == recipient:
                recipient_writer = w
                break
        if recipient_writer and not recipient_writer.is_closing():
            try:
                recipient_writer.write(f"/file {sender} {filename} {encoded}\n".encode())
                await recipient_writer.drain()
            except Exception as e:
                print(f"Ошибка при отправке файла: {e}")

    async def send_room_file(self, sender, room, filename, encoded, sender_writer):
        if room in self.rooms:
            for client in self.rooms[room]:
                if client != sender_writer and not client.is_closing():
                    try:
                        client.write(f"/roomfile {sender} {filename} {encoded}\n".encode())
                        await client.drain()
                    except Exception as e:
                        print(f"Ошибка отправки файла в комнату: {e}")

    async def disconnect_client(self, writer):
        name = self.client_names.get(writer)
        if not name:
            return
        for room, clients in self.rooms.items():
            if writer in clients:
                clients.remove(writer)
                await self.broadcast(f"❌ {name} отключился от комнаты {room}", room)
        if writer in self.client_names:
            del self.client_names[writer]
        writer.close()
        await writer.wait_closed()
        print(f"{name} отключился")

    async def process_messages(self):
        while True:
            name, room, message = await self.message_queue.get()
            await self.broadcast(f"[{name}]: {message}", room)
            self.message_queue.task_done()

    async def start(self, host='127.0.0.1', port=8890):
        server = await asyncio.start_server(self.handle_client, host, port)
        print(f"Сервер запущен на {host}:{port}")
        asyncio.create_task(self.process_messages())
        async with server:
            await server.serve_forever()

if __name__ == "__main__":
    asyncio.run(ChatServer().start())
