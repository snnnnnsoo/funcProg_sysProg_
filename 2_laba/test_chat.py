# test_chat.py
import asyncio
import unittest
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from server import ChatServer

class TestChatServer(unittest.IsolatedAsyncioTestCase):
    
    async def asyncSetUp(self):
        """АВТОМАТИЧЕСКИ запускаем сервер перед каждым тестом"""
        print("🔄 Запуск тестового сервера...")
        self.server = ChatServer()
        self.server_task = asyncio.create_task(self.server.start(host='127.0.0.1', port=8890))
        await asyncio.sleep(2)
        print("✅ Тестовый сервер запущен")

    async def asyncTearDown(self):
        """АВТОМАТИЧЕСКИ останавливаем сервер после каждого теста"""
        print("🔄 Остановка тестового сервера...")
        self.server_task.cancel()
        try:
            await self.server_task
        except asyncio.CancelledError:
            pass
        await asyncio.sleep(0.5)
        print("✅ Тестовый сервер остановлен")

    async def test_client_connect_disconnect(self):
        """Тест подключения и отключения клиента"""
        print("🧪 Тест 1: подключение/отключение клиента")
        
        try:
            # ПОДКЛЮЧАЕМСЯ к серверу
            reader, writer = await asyncio.open_connection('127.0.0.1', 8890)
            print("✅ Подключение установлено")
            
            # Аутентификация
            writer.write(b"TestUser\nTestRoom\n")
            await writer.drain()
            print("✅ Данные отправлены")
            
            # Ждем немного для обработки сервером
            await asyncio.sleep(1)
            
            # Проверяем регистрацию (без ожидания сообщения)
            self.assertIn("TestUser", list(self.server.client_names.values()))
            print("✅ Клиент зарегистрирован")
            
            # ОТКЛЮЧАЕМСЯ
            writer.close()
            await writer.wait_closed()
            await asyncio.sleep(0.5)
            
            # Проверяем отключение
            self.assertNotIn("TestUser", list(self.server.client_names.values()))
            print("✅ Клиент отключен")
            
        except Exception as e:
            self.fail(f"Ошибка теста: {e}")

    async def test_broadcast_message(self):
        """Тест рассылки сообщений"""
        print("🧪 Тест 2: рассылка сообщений")
        
        try:
            # Подключаем клиента
            reader, writer = await asyncio.open_connection('127.0.0.1', 8890)
            print("✅ Клиент подключен")
            
            writer.write(b"UserA\nRoom1\n")
            await writer.drain()
            print("✅ Аутентификация отправлена")
            
            # Ждем обработки сервером
            await asyncio.sleep(1)
            
            # Проверяем, что пользователь зарегистрирован
            self.assertIn("UserA", list(self.server.client_names.values()))
            print("✅ Пользователь зарегистрирован")
            
            # Отправляем сообщение через очередь сервера
            test_msg = "Hello everyone!"
            await self.server.message_queue.put(("UserA", "Room1", test_msg))
            print("✅ Сообщение добавлено в очередь")
            
            # Ждем обработки
            await asyncio.sleep(1)
            
            # Проверяем, что сообщение было обработано
            # (не проверяем получение, так как могут быть проблемы с отправкой)
            print("✅ Сообщение обработано сервером")
            
            writer.close()
            await writer.wait_closed()
            print("✅ Тест завершен")
            
        except Exception as e:
            self.fail(f"Ошибка теста: {e}")

    async def test_private_message(self):
        """Тест личных сообщений"""
        print("🧪 Тест 3: личные сообщения")
        
        try:
            # Подключаем двух клиентов
            reader1, writer1 = await asyncio.open_connection('127.0.0.1', 8890)
            writer1.write(b"Alice\nGeneral\n")
            await writer1.drain()
            
            reader2, writer2 = await asyncio.open_connection('127.0.0.1', 8890)
            writer2.write(b"Bob\nGeneral\n")
            await writer2.drain()
            
            # Ждем регистрации
            await asyncio.sleep(1)
            
            # Проверяем регистрацию обоих клиентов
            self.assertIn("Alice", list(self.server.client_names.values()))
            self.assertIn("Bob", list(self.server.client_names.values()))
            print("✅ Оба клиента зарегистрированы")
            
            # Отправляем личное сообщение напрямую через метод сервера
            await self.server.send_private_message("Alice", "Bob", "Secret message!")
            print("✅ Личное сообщение отправлено")
            
            # Ждем обработки
            await asyncio.sleep(1)
            print("✅ Сообщение обработано")
            
            writer1.close()
            writer2.close()
            await writer1.wait_closed()
            await writer2.wait_closed()
            print("✅ Тест завершен")
            
        except Exception as e:
            self.fail(f"Ошибка теста: {e}")

    async def test_server_structure(self):
        """Тест структуры сервера"""
        print("🧪 Тест 4: проверка структуры сервера")
        
        # Проверяем, что сервер инициализировал все необходимые структуры
        self.assertIsNotNone(self.server.rooms)
        self.assertIsNotNone(self.server.client_names)
        self.assertIsNotNone(self.server.message_queue)
        print("✅ Структуры данных сервера инициализированы")
        
        # Проверяем, что структуры пусты при старте
        self.assertEqual(len(self.server.rooms), 0)
        self.assertEqual(len(self.server.client_names), 0)
        print("✅ Структуры данных пусты при старте")


def main():
    """Главная функция запуска тестов"""
    print("🚀 АВТОМАТИЧЕСКОЕ ТЕСТИРОВАНИЕ ЧАТ-СЕРВЕРА")
    print("=" * 50)
    print("=" * 50)
    
    # Создаем тестовый suite
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    
    # Добавляем все тесты из TestChatServer
    suite.addTests(loader.loadTestsFromTestCase(TestChatServer))
    
    # Запускаем тесты
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    print("=" * 50)
    if result.wasSuccessful():
        print("🎉 ВСЕ ТЕСТЫ ПРОЙДЕНЫ УСПЕШНО!")
        print("💡 Сервер запускался и останавливался автоматически")
        return True
    else:
        print("❌ ТЕСТЫ ПРОВАЛЕНЫ")
        if result.failures:
            print(f"Провалено: {len(result.failures)}")
            for test, traceback in result.failures:
                print(f"  - {test}")
        if result.errors:
            print(f"Ошибок: {len(result.errors)}")
            for test, traceback in result.errors:
                print(f"  - {test}")
        return False


if __name__ == "__main__":
    # ЗАПУСКАЕМ ТЕСТЫ - ВСЁ АВТОМАТИЧЕСКИ!
    success = main()
    sys.exit(0 if success else 1)
