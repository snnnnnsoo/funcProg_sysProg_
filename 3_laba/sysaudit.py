#!/usr/bin/env python3
import os
import sys
import sqlite3
import logging
import time
import threading
from datetime import datetime, timedelta
import json
import socket
# === Принудительно импортируем requests ===
try:
    import requests
    REQUESTS_AVAILABLE = True
except Exception as e:
    print(f"requests import failed: {e}", file=sys.stderr)
    REQUESTS_AVAILABLE = False

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

try:
    import psutil
    PSUTIL_AVAILABLE = True
except:
    PSUTIL_AVAILABLE = False

# === Пути ===
BASE_DIR = '/var/log/sysaudit'
DB_PATH = f'{BASE_DIR}/audit.db'
LOG_PATH = f'{BASE_DIR}/sysaudit.log'
HISTOGRAM_PATH = f'{BASE_DIR}/histogram.png'

db_lock = threading.Lock()

class SysAudit:
    def __init__(self):
        os.makedirs(BASE_DIR, exist_ok=True)
        self.logger = self._setup_logging()
        self.config = self._load_config()
        self.db_conn = self._setup_database()
        self.running = True
        self.telegram_offset = 0
        self.known_pids = set(p.pid for p in psutil.process_iter()) if PSUTIL_AVAILABLE else set()
        self.logger.info("SysAudit инициализирован")
        self._send_telegram("SysAudit запущен!\nГотов к работе.")

    def _setup_logging(self):
        logging.basicConfig(
            level=logging.DEBUG,
            format='%(asctime)s [%(levelname)s] %(message)s',
            handlers=[
                logging.FileHandler(LOG_PATH),
                logging.StreamHandler(sys.stdout)
            ]
        )
        return logging.getLogger('SysAudit')

    def _load_config(self):
        config = {
            'Telegram': {
                'enabled': 'true',
                'bot_token': '8471171354:AAHFGilBygJZ4Vyt3NJmm2SkRrx5zu5U-7I',
                'chat_id': '1421440059',
                'threshold_cpu': '80',
                'threshold_mem': '80'
            },
            'Monitoring': {'monitor_interval': '30'}
        }
        try:
            import configparser
            cp = configparser.ConfigParser()
            if os.path.exists('/etc/sysaudit.conf'):
                cp.read('/etc/sysaudit.conf')
                for s in cp.sections():
                    config[s] = dict(cp[s])
                self.logger.info("Конфиг загружен из /etc/sysaudit.conf")
        except Exception as e:
            self.logger.warning(f"Ошибка чтения конфига: {e}")
        return config

    def _setup_database(self):
        conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                event_type TEXT,
                user TEXT,
                details TEXT
            )
        ''')
        conn.commit()
        self.log_event('system_start', {'message': 'SysAudit запущен'})
        return conn

    def _send_telegram(self, text="", photo_path=None):
        if not REQUESTS_AVAILABLE:
            self.logger.error("Telegram: requests недоступен")
            return False
        tg = self.config.get('Telegram', {})
        if tg.get('enabled', 'false').lower() != 'true':
            return False
        token = tg.get('bot_token', '').strip()
        chat_id = tg.get('chat_id', '').strip()
        if not token or not chat_id:
            self.logger.error("Telegram: token или chat_id пустые")
            return False
        try:
            if photo_path and os.path.exists(photo_path):
                with open(photo_path, 'rb') as f:
                    url = f"https://api.telegram.org/bot{token}/sendPhoto"
                    files = {'photo': f}
                    data = {'chat_id': chat_id, 'caption': text}
                    r = requests.post(url, data=data, files=files, timeout=15)
            else:
                url = f"https://api.telegram.org/bot{token}/sendMessage"
                data = {'chat_id': chat_id, 'text': text, 'parse_mode': 'HTML'}
                r = requests.post(url, data=data, timeout=15)
            if r.status_code == 200:
                self.logger.info(f"Telegram: отправлено → {text[:40]}")
                return True
            else:
                self.logger.error(f"Telegram error {r.status_code}: {r.text}")
                return False
        except Exception as e:
            self.logger.error(f"Telegram исключение: {e}")
            return False

    def _telegram_polling(self):
        if not REQUESTS_AVAILABLE:
            self.logger.error("Telegram polling: requests недоступен")
            return
        token = self.config['Telegram'].get('bot_token', '').strip()
        if not token:
            self.logger.error("Telegram: нет токена")
            return
        self.logger.info("Telegram polling: ЗАПУЩЕН")
        while self.running:
            try:
                url = f"https://api.telegram.org/bot{token}/getUpdates"
                params = {'offset': self.telegram_offset, 'timeout': 10}
                r = requests.get(url, params=params, timeout=20)
                data = r.json()
                if not data.get('ok', False):
                    self.logger.warning(f"getUpdates ошибка: {data}")
                    time.sleep(10)
                    continue
                for update in data.get('result', []):
                    self.telegram_offset = update['update_id'] + 1
                    msg = update.get('message', {})
                    text = msg.get('text', '').strip()
                    chat_id = str(msg.get('chat', {}).get('id', ''))
                    self.logger.info(f"Получено сообщение: '{text}' от {chat_id}")
                    if text.lower() == '/stats':
                        stats = self._get_stats()
                        msg_text = "<b>Статистика SysAudit</b>\n"
                        for k, v in stats.items():
                            msg_text += f"• <code>{k}</code>: {v}\n"
                        self._send_telegram(msg_text)
                    elif text.lower() == '/histogram':
                        path = self._generate_histogram()
                        if path:
                            self._send_telegram("Гистограмма событий (1 час)", path)
                        else:
                            self._send_telegram("Нет данных для гистограммы")
                time.sleep(1)
            except Exception as e:
                self.logger.error(f"Polling сбой: {e}")
                time.sleep(10)

    def _get_stats(self):
        try:
            c = self.db_conn.cursor()
            c.execute('SELECT event_type, COUNT(*) FROM events GROUP BY event_type')
            return dict(c.fetchall())
        except Exception as e:
            self.logger.error(f"Stats error: {e}")
            return {"error": "DB недоступна"}

    def _generate_histogram(self):
        try:
            start = (datetime.now() - timedelta(hours=1)).isoformat()
            c = self.db_conn.cursor()
            c.execute('SELECT event_type, COUNT(*) FROM events WHERE timestamp > ? GROUP BY event_type', (start,))
            data = dict(c.fetchall())
            if not data:
                return None
            plt.figure(figsize=(9, 5))
            plt.bar(data.keys(), data.values(), color='#4CAF50')
            plt.title('События за последний час')
            plt.xlabel('Тип события')
            plt.ylabel('Количество')
            plt.xticks(rotation=45, ha='right')
            plt.tight_layout()
            plt.savefig(HISTOGRAM_PATH, dpi=150)
            plt.close()
            self.logger.info(f"Гистограмма сохранена: {HISTOGRAM_PATH}")
            return HISTOGRAM_PATH
        except Exception as e:
            self.logger.error(f"Histogram error: {e}")
            return None

    def log_event(self, event_type, details):
        try:
            with db_lock:
                c = self.db_conn.cursor()
                c.execute(
                    'INSERT INTO events (timestamp, event_type, user, details) VALUES (?, ?, ?, ?)',
                    (datetime.now().isoformat(), event_type, os.getenv('USER', 'system'), json.dumps(details))
                )
                self.db_conn.commit()
                if event_type == 'system_stats':
                    cpu = details.get('cpu_percent', 0)
                    mem = details.get('memory_percent', 0)
                    tc = int(self.config['Telegram'].get('threshold_cpu', 80))
                    tm = int(self.config['Telegram'].get('threshold_mem', 80))
                    if cpu > tc or mem > tm:
                        self._send_telegram(f"ВЫСОКАЯ НАГРУЗКА!\nCPU: {cpu}%\nRAM: {mem}%")
        except Exception as e:
            self.logger.error(f"Log error: {e}")

    def monitor_processes(self):
        interval = int(self.config['Monitoring'].get('monitor_interval', '30'))
        self.logger.info(f"Мониторинг запущен (интервал: {interval}с)")
        while self.running:
            try:
                if PSUTIL_AVAILABLE:
                    # System stats
                    cpu = psutil.cpu_percent(interval=1)
                    mem = psutil.virtual_memory()
                    disk = psutil.disk_usage('/')
                    self.log_event('system_stats', {
                        'cpu_percent': round(cpu, 1),
                        'memory_percent': mem.percent,
                        'memory_used_gb': round(mem.used / (1024**3), 2),
                        'disk_percent': disk.percent
                    })
                    
                    # Network stats
                    net = psutil.net_connections()
                    total_conn = len(net)
                    tcp_conn = sum(1 for c in net if c.type == socket.SOCK_STREAM)
                    udp_conn = sum(1 for c in net if c.type == socket.SOCK_DGRAM)
                    self.log_event('network_stats', {
                        'total_connections': total_conn,
                        'tcp_connections': tcp_conn,
                        'udp_connections': udp_conn
                    })
                    
                    # Process start (new processes)
                    current_pids = set(p.pid for p in psutil.process_iter())
                    new_pids = current_pids - self.known_pids
                    for pid in new_pids:
                        try:
                            proc = psutil.Process(pid)
                            details = {
                                'pid': pid,
                                'name': proc.name(),
                                'username': proc.username(),
                                'create_time': datetime.fromtimestamp(proc.create_time()).isoformat(),
                                'cpu_percent': proc.cpu_percent(interval=0.1),
                                'memory_percent': proc.memory_percent()
                            }
                            self.log_event('process_start', details)
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass
                    self.known_pids = current_pids
                    
                    # Process info (top 5 by CPU)
                    top_processes = sorted(
                        psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent', 'username']),
                        key=lambda p: p.info['cpu_percent'],
                        reverse=True
                    )[:5]
                    for proc_info in top_processes:
                        details = {
                            'pid': proc_info.info['pid'],
                            'name': proc_info.info['name'],
                            'cpu_percent': proc_info.info['cpu_percent'],
                            'memory_percent': proc_info.info['memory_percent'],
                            'username': proc_info.info['username']
                        }
                        self.log_event('process_info', details)
                    
                time.sleep(interval)
            except Exception as e:
                self.logger.error(f"Monitor error: {e}")
                time.sleep(10)

    def run(self):
        self.logger.info("Запуск потоков...")
        # Запускаем мониторинг
        if PSUTIL_AVAILABLE:
                    threading.Thread(target=self.monitor_processes, daemon=True).start()
                # Запускаем Telegram polling БЕЗ УСЛОВИЙ
                threading.Thread(target=self._telegram_polling, daemon=True).start()
        try:
            while self.running:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

        def stop(self):
            self.running = False
            if self.db_conn:
                self.db_conn.close()
            self.logger.info("SysAudit остановлен")

def main():
    if len(sys.argv) < 2:
        print("Usage: sysaudit start|stop|status")
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == 'start':
        SysAudit().run()
    elif cmd == 'status':
        print("Проверь: journalctl -u sysaudit -n 20")
    elif cmd == 'stop':
        os.system("systemctl stop sysaudit")
    else:
        print("Неизвестная команда")

if __name__ == '__main__':
    main()