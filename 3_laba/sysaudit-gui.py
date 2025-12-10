#!/usr/bin/env python3
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib
import sqlite3
import json
from datetime import datetime, timedelta
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import os
import configparser
# Пытаемся импортировать requests для Telegram
try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False
    print("requests not available, Telegram disabled in GUI", file=sys.stderr)

class SysAuditGUI:
    def __init__(self):
        try:
            # Проверяем существование базы данных
            if not os.path.exists('/var/log/sysaudit/audit.db'):
                self.show_error_dialog("Database not found at /var/log/sysaudit/audit.db")
                exit(1)
            self.db_conn = sqlite3.connect('/var/log/sysaudit/audit.db')
            self.current_filter = None
        except Exception as e:
            print(f"Failed to connect to database: {e}")
            self.show_error_dialog(f"Failed to connect to database: {e}")
            exit(1)

    def create_main_window(self):
        # Главное окно
        window = Gtk.Window(title="System Audit - Event Viewer")
        window.set_default_size(1200, 700)
        window.connect("destroy", Gtk.main_quit)
        # Основной контейнер
        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        window.add(main_box)
        # Панель управления
        control_box = Gtk.Box(spacing=6)
        main_box.pack_start(control_box, False, False, 0)
        # Поле поиска по типу события
        filter_label = Gtk.Label(label="Filter by event type:")
        control_box.pack_start(filter_label, False, False, 0)
        self.event_type_combo = Gtk.ComboBoxText()
        self.event_type_combo.append_text("all") # Все события
        self.event_type_combo.append_text("system_stats") # Статистика системы
        self.event_type_combo.append_text("process_info") # Информация о процессах
        self.event_type_combo.append_text("process_start") # Запуск процессов
        self.event_type_combo.append_text("network_stats") # Сетевая статистика
        self.event_type_combo.append_text("system_start") # Запуск системы
        self.event_type_combo.set_active(0)
        control_box.pack_start(self.event_type_combo, False, False, 0)
        # Кнопка поиска
        search_button = Gtk.Button(label="Apply Filter")
        search_button.connect("clicked", self.on_search_clicked)
        control_box.pack_start(search_button, False, False, 0)
        # Кнопка сброса
        clear_button = Gtk.Button(label="Clear Filter")
        clear_button.connect("clicked", self.on_clear_clicked)
        control_box.pack_start(clear_button, False, False, 0)
        # Кнопка обновления
        refresh_button = Gtk.Button(label="Refresh")
        refresh_button.connect("clicked", self.on_refresh_clicked)
        control_box.pack_start(refresh_button, False, False, 0)
        # Кнопка отчёта
        report_button = Gtk.Button(label="Generate Report")
        report_button.connect("clicked", self.on_report_clicked)
        control_box.pack_start(report_button, False, False, 0)
        # Кнопка статистики
        stats_button = Gtk.Button(label="Show Statistics")
        stats_button.connect("clicked", self.on_stats_clicked)
        control_box.pack_start(stats_button, False, False, 0)
        # Кнопка отправки в Telegram (только если requests доступен)
        if REQUESTS_AVAILABLE:
            telegram_button = Gtk.Button(label="Send Stats to Telegram")
            telegram_button.connect("clicked", self.send_stats_to_telegram)
            control_box.pack_start(telegram_button, False, False, 0)
        # Создаём TreeView для отображения событий
        self.create_events_treeview(main_box)
        # Область деталей события
        details_frame = Gtk.Frame(label="Event Details")
        main_box.pack_start(details_frame, True, True, 0)
        details_scrolled = Gtk.ScrolledWindow()
        details_scrolled.set_policy(Gtk.PolicyType.AUTOMATIC,

        Gtk.PolicyType.AUTOMATIC)
        details_scrolled.set_min_content_height(200)
        details_frame.add(details_scrolled)
        self.details_text = Gtk.TextView()
        self.details_text.set_editable(False)
        self.details_text.set_wrap_mode(Gtk.WrapMode.WORD)
        details_scrolled.add(self.details_text)
        # Загружаем события
        self.load_events()
        window.show_all()

    def create_events_treeview(self, parent):
        # Фрейм для списка событий
        events_frame = Gtk.Frame(label="Events List")
        parent.pack_start(events_frame, True, True, 0)
        # ScrolledWindow для прокрутки
        scrolled_window = Gtk.ScrolledWindow()
        scrolled_window.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        events_frame.add(scrolled_window)
        # Создаём модель данных (расширили для PID, Name, CPU%, MEM%)
        self.events_liststore = Gtk.ListStore(int, str, str, str, str, str, str, str, str)
        # Создаём TreeView
        treeview = Gtk.TreeView(model=self.events_liststore)
        treeview.connect("cursor-changed", self.on_event_selected)
        scrolled_window.add(treeview)
        # Колонки (добавили PID, Process Name, CPU%, MEM%)
        columns = [
            ("ID", 0),
            ("Timestamp", 1),
            ("Event Type", 2),
            ("User", 3),
            ("PID", 5),
            ("Process Name", 6),
            ("CPU %", 7),
            ("MEM %", 8),
            ("Short Details", 4)
        ]
        for title, col_id in columns:
            renderer = Gtk.CellRendererText()
            column = Gtk.TreeViewColumn(title, renderer, text=col_id)
            column.set_resizable(True)
            column.set_sort_column_id(col_id)
            treeview.append_column(column)
        # Настраиваем сортировку
        self.events_liststore.set_sort_column_id(0, Gtk.SortType.DESCENDING)

    def load_events(self, event_type=None):
        """Загрузка событий из базы данных"""
        self.events_liststore.clear()
        try:
            cursor = self.db_conn.cursor()
            if event_type and event_type != "all":
                cursor.execute(
                    'SELECT id, timestamp, event_type, user, details FROM events WHERE event_type = ? ORDER BY id DESC LIMIT 1000',
                    (event_type,)
                )
            else:
                cursor.execute(
                    'SELECT id, timestamp, event_type, user, details FROM events ORDER BY id DESC LIMIT 1000'
                )
            for row in cursor.fetchall():
                id_, timestamp, event_type, user, details = row
                # Форматируем timestamp
                try:
                    dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                    formatted_time = dt.strftime("%Y-%m-%d %H:%M:%S")
                except:
                    formatted_time = timestamp
                # Создаём короткое описание
                try:
                    details_dict = json.loads(details)
                    short_details = self.get_short_details(details_dict, event_type)
                    # Извлекаем PID, Name, CPU%, MEM% для отдельных колонок
                    pid = str(details_dict.get('pid', '')) if 'pid' in details_dict else ''
                    name = details_dict.get('name', '') if 'name' in details_dict else ''
                    cpu = f"{details_dict.get('cpu_percent', 0):.1f}%" if 'cpu_percent' in details_dict else ''
                    mem = f"{details_dict.get('memory_percent', 0):.1f}%" if 'memory_percent' in details_dict else ''
                except:
                    short_details = details[:100] + "..." if len(details) > 100 else details
                    pid = ''
                    name = ''
                    cpu = ''
                    mem = ''
                self.events_liststore.append([id_, formatted_time, event_type, user, short_details, pid, name, cpu, mem])
        except Exception as e:
            self.show_error_dialog(f"Error loading events: {e}")

    def get_short_details(self, details, event_type):

        """Создаёт короткое описание события"""
        if event_type == 'system_stats':
            return f"CPU: {details.get('cpu_percent', 0):.1f}%, Mem: {details.get('memory_percent', 0):.1f}%, Disk: {details.get('disk_percent', 0):.1f}%"
        elif event_type == 'process_info':
            return f"{details.get('name', '?')} (PID: {details.get('pid', '?')}) - CPU: {details.get('cpu_percent', 0):.1f}%"
        elif event_type == 'process_start':
            return f"New: {details.get('name', '?')} (PID: {details.get('pid', '?')}) by {details.get('username', '?')}"
        elif event_type == 'network_stats':
            return f"Connections: {details.get('total_connections', 0)} (TCP: {details.get('tcp_connections', 0)}, UDP: {details.get('udp_connections', 0)})"
        elif event_type == 'system_start':
            return details.get('message', 'System started')
        else:
            details_str = json.dumps(details)
            return details_str[:100] + "..." if len(details_str) > 100 else details_str

    def on_event_selected(self, treeview):
        """Обработчик выбора события в списке"""
        selection = treeview.get_selection()
        model, treeiter = selection.get_selected()
        if treeiter is not None:
            event_id = model[treeiter][0]
            self.show_event_details(event_id)

    def show_event_details(self, event_id):
        """Показывает детали выбранного события"""
        try:
            cursor = self.db_conn.cursor()
            cursor.execute(
                'SELECT timestamp, event_type, user, details FROM events WHERE id = ?',
                (event_id,)
            )
            result = cursor.fetchone()
            if result:
                timestamp, event_type, user, details = result
                # Форматируем вывод
                buffer = self.details_text.get_buffer()
                buffer.set_text("")
                try:
                    details_dict = json.loads(details)
                    formatted_details = json.dumps(details_dict, indent=2, ensure_ascii=False)
                except:
                    formatted_details = details
                text = f"""Event ID: {event_id}
Timestamp: {timestamp}
Event Type: {event_type}
User: {user}
Details:
{formatted_details}"""
                buffer.set_text(text)
        except Exception as e:
            self.show_error_dialog(f"Error loading event details: {e}")

    def on_search_clicked(self, button):
        """Обработчик поиска"""
        event_type = self.event_type_combo.get_active_text()
        if event_type and event_type != "all":
            self.current_filter = event_type
            self.load_events(event_type)
            self.update_window_title(f" - Filter: {event_type}")
        else:
            self.on_clear_clicked(button)

    def on_clear_clicked(self, button):
        """Обработчик сброса фильтра"""
        self.event_type_combo.set_active(0)
        self.current_filter = None
        self.load_events()
        self.update_window_title("")

    def on_refresh_clicked(self, button):
        """Обработчик обновления"""
        self.load_events(self.current_filter)

    def update_window_title(self, suffix):
        """Обновляет заголовок окна"""
        window = self.event_type_combo.get_toplevel()
        base_title = "System Audit - Event Viewer"
        window.set_title(base_title + suffix)

    def on_report_clicked(self, button):
        """Генерация отчёта"""
        try:
            start_time = (datetime.now() - timedelta(hours=1)).isoformat()
            end_time = datetime.now().isoformat()
            cursor = self.db_conn.cursor()
            cursor.execute(
                'SELECT event_type, COUNT(*) FROM events WHERE timestamp BETWEEN ? AND ? GROUP BY event_type',
                (start_time, end_time)
            )
            results = cursor.fetchall()
            stats = dict(results)
            # Создаём график
            plt.figure(figsize=(12, 8))
            if stats:
                plt.bar(stats.keys(), stats.values()) 
                plt.xticks(rotation=45

twydhdh, [Nov 18, 2025 at 21:53]
)
                plt.title('System Events Statistics (Last 1 hour)')
                plt.tight_layout()
                plt.savefig('/var/log/sysaudit/report.png')
                plt.close()
            # Показываем диалог с результатами
            dialog_text = f"Report generated for last 1 hour\n\nStatistics:\n" + \
                          "\n".join([f"{k}: {v} events" for k, v in stats.items()]) + \
                          f"\n\nTotal events: {sum(stats.values())}\n" + \
                          "Chart saved to: /var/log/sysaudit/report.png"
            dialog = Gtk.MessageDialog(
                transient_for=button.get_toplevel(),
                message_type=Gtk.MessageType.INFO,
                buttons=Gtk.ButtonsType.OK,
                text=dialog_text
            )
            dialog.run()
            dialog.destroy()
        except Exception as e:
            self.show_error_dialog(f"Error generating report: {e}")

    def on_stats_clicked(self, button):
        """Показывает статистику"""
        try:
            cursor = self.db_conn.cursor()
            cursor.execute('SELECT COUNT(*) FROM events')
            total_events = cursor.fetchone()[0]
            cursor.execute('SELECT event_type, COUNT(*) FROM events GROUP BY event_type ORDER BY COUNT(*) DESC')
            stats = cursor.fetchall()
            cursor.execute('SELECT MIN(timestamp), MAX(timestamp) FROM events')
            time_range = cursor.fetchone()
            stats_text = f"Database Statistics:\n\n"
            stats_text += f"Total events: {total_events}\n"
            stats_text += f"Time range: {time_range[0]} to {time_range[1]}\n\n"
            stats_text += "Events by type:\n"
            for event_type, count in stats:
                percentage = (count / total_events) * 100 if total_events > 0 else 0
                stats_text += f" {event_type}: {count} events ({percentage:.1f}%)\n"
            dialog = Gtk.MessageDialog(
                transient_for=button.get_toplevel(),
                message_type=Gtk.MessageType.INFO,
                buttons=Gtk.ButtonsType.OK,
                text=stats_text
            )
            dialog.run()
            dialog.destroy()
        except Exception as e:
            self.show_error_dialog(f"Error loading statistics: {e}")

    def send_stats_to_telegram(self, button):
        """Отправка статистики в Telegram из GUI"""
        if not REQUESTS_AVAILABLE:
            self.show_error_dialog("requests library not installed")
            return
        try:
            cp = configparser.ConfigParser()
            cp.read('/etc/sysaudit.conf')
            token = cp.get('Telegram', 'bot_token', fallback='').strip()
            chat_id = cp.get('Telegram', 'chat_id', fallback='').strip()
            if not token or not chat_id:
                self.show_error_dialog("Telegram token or chat_id not set in /etc/sysaudit.conf")
                return
            # Получаем статистику
            cursor = self.db_conn.cursor()
            cursor.execute('SELECT event_type, COUNT(*) FROM events GROUP BY event_type')
            stats = dict(cursor.fetchall())
            msg = "<b>SysAudit GUI Stats</b>\n" + \
                  "\n".join([f"• {k}: {v}" for k, v in stats.items()]) + \
                  f"\n\nTotal: {sum(stats.values())} events"
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            data = {"chat_id": chat_id, "text": msg, "parse_mode": "HTML"}
            response = requests.post(url, data=data, timeout=10)
            if response.status_code == 200:
                self.show_info("Statistics sent to Telegram!")
            else:
                self.show_error_dialog(f"Telegram error: {response.text}")
        except Exception as e:
            self.show_error_dialog(f"Send failed: {e}")

    def show_error_dialog(self, message):
        """Показывает диалог ошибки"""
        dialog = Gtk.MessageDialog(
            transient_for=None,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK,
            text=message
            )
        dialog.run()
        dialog.destroy()

    def show_info(self, message):
        """Показывает информационное сообщение"""
        dialog = Gtk.MessageDialog(
            transient_for=None,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK,
            text=message
        )
        dialog.run()
        dialog.destroy()

    def run(self):
        """Запуск GUI"""
        self.create_main_window()
        Gtk.main()

if __name__ == '__main__':
    gui = SysAuditGUI()
    gui.run()
