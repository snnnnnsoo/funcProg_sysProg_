#!/usr/bin/env python3
import os
import subprocess
import time
import threading
from collections import defaultdict, deque
from scapy.all import sniff, IP, ICMP, TCP, UDP, send
import tkinter as tk
from tkinter import ttk, messagebox

INTERFACE = "enp0s1"  
RATE_LIMIT_COUNT = 50  
RATE_LIMIT_WINDOW = 5.0 

PORT_SCAN_THRESHOLD = 10  
LARGE_PACKET_SIZE = 1500 

packet_times = defaultdict(deque)  
port_scan_attempts = defaultdict(set)  
large_packets_count = defaultdict(int) 
_banned_ips = set()
_ban_reasons = {}
_suspicious_ips = {} 

root = tk.Tk()
root.title("Traffic Guard")
root.geometry("1200x800")

paned_window = ttk.PanedWindow(root, orient=tk.HORIZONTAL)
paned_window.pack(fill="both", expand=True, padx=5, pady=5)

# Область 1: Лог событий
log_frame = ttk.Frame(paned_window)
paned_window.add(log_frame, weight=1)

ttk.Label(log_frame, text="Лог событий", font=("Arial", 12, "bold")).pack(pady=5)

log_text = tk.Text(log_frame, height=20)
log_text.pack(side="left", fill="both", expand=True)

log_scrollbar = ttk.Scrollbar(log_frame, command=log_text.yview)
log_scrollbar.pack(side="right", fill="y")
log_text.config(yscrollcommand=log_scrollbar.set)

# Область 2: Подозрительные IP
suspicious_frame = ttk.Frame(paned_window)
paned_window.add(suspicious_frame, weight=1)

ttk.Label(suspicious_frame, text="Подозрительные IP", font=("Arial", 12, "bold")).pack(pady=5)

# Кнопки управления подозрительными IP
suspicious_button_frame = ttk.Frame(suspicious_frame)
suspicious_button_frame.pack(fill="x", pady=5)

btn_block_selected = ttk.Button(suspicious_button_frame, text="Заблокировать выбранный", command=lambda: block_selected_suspicious())
btn_block_selected.pack(side="left", padx=2)

btn_clear_suspicious = ttk.Button(suspicious_button_frame, text="Очистить список", command=lambda: clear_suspicious_list())
btn_clear_suspicious.pack(side="left", padx=2)

# Таблица подозрительных IP
suspicious_tree_frame = ttk.Frame(suspicious_frame)
suspicious_tree_frame.pack(fill="both", expand=True)

suspicious_tree = ttk.Treeview(suspicious_tree_frame, columns=("IP", "Reason", "FirstSeen", "Count"), show="headings", height=15)
suspicious_tree.heading("IP", text="IP адрес")
suspicious_tree.heading("Reason", text="Причина подозрений")
suspicious_tree.heading("FirstSeen", text="Первое обнаружение")
suspicious_tree.heading("Count", text="Количество срабатываний")
suspicious_tree.column("IP", width=120)
suspicious_tree.column("Reason", width=200)
suspicious_tree.column("FirstSeen", width=120)
suspicious_tree.column("Count", width=100)

suspicious_tree_scrollbar = ttk.Scrollbar(suspicious_tree_frame, command=suspicious_tree.yview)
suspicious_tree_scrollbar.pack(side="right", fill="y")
suspicious_tree.config(yscrollcommand=suspicious_tree_scrollbar.set)

suspicious_tree.pack(side="left", fill="both", expand=True)

# Область 3: Заблокированные IP
banned_frame = ttk.Frame(paned_window)
paned_window.add(banned_frame, weight=1)

ttk.Label(banned_frame, text="Заблокированные IP", font=("Arial", 12, "bold")).pack(pady=5)

# Кнопки управления заблокированными IP
banned_button_frame = ttk.Frame(banned_frame)
banned_button_frame.pack(fill="x", pady=5)

btn_unban_selected = ttk.Button(banned_button_frame, text="Разблокировать выбранный", command=lambda: unban_selected())
btn_unban_selected.pack(side="left", padx=2)

btn_unban_all = ttk.Button(banned_button_frame, text="Разблокировать все", command=lambda: unban_all())
btn_unban_all.pack(side="left", padx=2)

btn_manual_unban = ttk.Button(banned_button_frame, text="Ручная разблокировка", command=lambda: manual_unban_ip())
btn_manual_unban.pack(side="left", padx=2)

# Таблица заблокированных IP
banned_tree_frame = ttk.Frame(banned_frame)
banned_tree_frame.pack(fill="both", expand=True)

banned_tree = ttk.Treeview(banned_tree_frame, columns=("IP", "Reason", "Time"), show="headings", height=15)
banned_tree.heading("IP", text="IP адрес")
banned_tree.heading("Reason", text="Причина блокировки")
banned_tree.heading("Time", text="Время блокировки")
banned_tree.column("IP", width=120)
banned_tree.column("Reason", width=200)
banned_tree.column("Time", width=120)

banned_tree_scrollbar = ttk.Scrollbar(banned_tree_frame, command=banned_tree.yview)
banned_tree_scrollbar.pack(side="right", fill="y")
banned_tree.config(yscrollcommand=banned_tree_scrollbar.set)

banned_tree.pack(side="left", fill="both", expand=True)

paned_window.sashpos(0, 400)  
paned_window.sashpos(1, 800)  
def gui_log(msg):
    print(msg)
    log_text.insert(tk.END, msg + "\n")
    log_text.see(tk.END)

def update_suspicious_list():

    suspicious_tree.delete(*suspicious_tree.get_children())
    for ip, info in _suspicious_ips.items():
        suspicious_tree.insert("", "end", values=(
            ip, 
            info['reason'], 
            info['first_seen'],
            info['count']
        ))

def update_banned_list():
    banned_tree.delete(*banned_tree.get_children())
    for ip in _banned_ips:
        reason = _ban_reasons.get(ip, "Причина не указана")
        ban_time = time.strftime('%H:%M:%S')
        banned_tree.insert("", "end", values=(ip, reason, ban_time))

def periodic_update():
    update_suspicious_list()
    update_banned_list()
    root.after(5000, periodic_update)

def add_suspicious_ip(ip, reason):
    now = time.strftime('%H:%M:%S')
    if ip in _suspicious_ips:
        # Увеличиваем счетчик если IP уже в списке
        _suspicious_ips[ip]['count'] += 1
        _suspicious_ips[ip]['reason'] = reason  # Обновляем причину
    else:
        # Добавляем новый IP
        _suspicious_ips[ip] = {
            'reason': reason,
            'first_seen': now,
            'count': 1
        }
    
    gui_log(f"[!] Подозрительный IP добавлен в список: {ip} - {reason}")

def block_selected_suspicious():
    selection = suspicious_tree.selection()
    if not selection:
        messagebox.showwarning("Внимание", "Выберите IP для блокировки")
        return
    
    ip = suspicious_tree.item(selection[0])['values'][0]
    reason = suspicious_tree.item(selection[0])['values'][1]
    
    if messagebox.askyesno("Блокировка", f"Заблокировать IP {ip}?\nПричина: {reason}"):
        success = ban_ip_firewall(ip, reason)
        if success:
            if ip in _suspicious_ips:
                del _suspicious_ips[ip]

def clear_suspicious_list():
    if not _suspicious_ips:
        messagebox.showinfo("Информация", "Список подозрительных IP пуст")
        return
        
    if messagebox.askyesno("Очистка", "Очистить весь список подозрительных IP?"):
        _suspicious_ips.clear()
        gui_log("[+] Список подозрительных IP очищен")

def ban_ip_firewall(ip, reason=None):
    if not os.geteuid() == 0:
        gui_log(f"[!] Нужно запустить скрипт с root для блокировки IP {ip}")
        return False
    
    if ip in _banned_ips:
        gui_log(f"[+] IP {ip} уже заблокирован (локально).")
        return True
    
    try:
        subprocess.run(["iptables", "-I", "INPUT", "-s", ip, "-j", "DROP"], check=True)
        subprocess.run(["iptables", "-I", "OUTPUT", "-d", ip, "-j", "DROP"], check=True)
        _banned_ips.add(ip)        
        
        if reason is None:        
            reason = "Rate limit превышен"         
        _ban_reasons[ip] = reason        
                
        gui_log(f"[+] IP {ip} реально заблокирован на уровне ОС. Причина: {reason}")        
        return True    
    except subprocess.CalledProcessError as e:        
        gui_log(f"[!] Ошибка при добавлении правила iptables для {ip}: {e}")        
        return False
def unban_ip_firewall(ip):    
    if not os.geteuid() == 0:        
        gui_log(f"[!] Нужно запустить скрипт с root для разблокировки IP {ip}")        
        return False        
    if ip not in _banned_ips:        
        gui_log(f"[+] IP {ip} не найден в списке заблокированных.")        
        return False        
    try:   
        reason = _ban_reasons.get(ip, "неизвестно")        
                
        subprocess.run(["iptables", "-D", "INPUT", "-s", ip, "-j", "DROP"], check=True)        
        subprocess.run(["iptables", "-D", "OUTPUT", "-d", ip, "-j", "DROP"], check=True)        
        _banned_ips.remove(ip)        
        if ip in _ban_reasons:        
            del _ban_reasons[ip]        
                
        gui_log(f"[+] IP {ip} разблокирован. Был заблокирован за: {reason}")        
        return True    
    except subprocess.CalledProcessError as e:        
        gui_log(f"[!] Ошибка при удалении правила iptables для {ip}: {e}")        
        return False
    
def unban_selected():    
    selection = banned_tree.selection()    
    if selection:        
        ip = banned_tree.item(selection[0])['values'][0]        
        reason = _ban_reasons.get(ip, "неизвестно")        
    if messagebox.askyesno("Разблокировка",         
                        f"Вы уверены, что хотите разблокировать IP {ip}?\n"        
                        f"Причина блокировки: {reason}"):        
        unban_ip_firewall(ip)    
    else:        
        messagebox.showwarning("Внимание", "Выберите IP для разблокировки")
        
def unban_all():    
    if not _banned_ips:        
        messagebox.showinfo("Информация", "Нет заблокированных IP")        
        return        
    blocked_info = []    
    for ip in _banned_ips:        
        reason = _ban_reasons.get(ip, "неизвестно")        
        blocked_info.append(f"{ip} - {reason}")        
        blocked_list = "\n".join(blocked_info)        
    if messagebox.askyesno("Разблокировка",         
                    f"Вы уверены, что хотите разблокировать ВСЕ IP?\n\n"        
                    f"Заблокированные IP:\n{block_list}"):        
        ips = list(_banned_ips)        
        for ip in ips:        
            unban_ip_firewall(ip)        
        messagebox.showinfo("Разблокировка", "Все IP были разблокированы.")
        
def manual_unban_ip():    
    def perform_unban():        
        ip = ip_entry.get().strip()        
        if not ip:        
            messagebox.showwarning("Ошибка", "Введите IP адрес")        
            return        
                    
        if not all(part.isdigit() and 0 <= int(part) <= 255 for part in ip.split('.')) or len(ip.split('.')) != 4:        
            messagebox.showwarning("Ошибка", "Введите корректный IP адрес")        
            return        
                    
        if ip not in _banned_ips:        
            messagebox.showinfo("Информация", f"IP {ip} не найден в списке заблокированных")        
            unban_window.destroy()        
            return        
                    
        if messagebox.askyesno("Разблокировка", f"Вы уверены, что хотите разблокировать IP {ip}?"):        
            unban_ip_firewall(ip)        
            unban_window.destroy()    
    unban_window = tk.Toplevel(root)    
    unban_window.title("Ручная разблокировка IP")   
    unban_window.geometry("300x150")    
    unban_window.transient(root)   
    unban_window.grab_set()        
    ttk.Label(unban_window, text="Введите IP адрес для разблокировки:").pack(pady=10)        
    ip_entry = ttk.Entry(unban_window, width=20)    
    ip_entry.pack(pady=5)   
    ip_entry.focus()        
    button_frame = ttk.Frame(unban_window)

button_frame.pack(pady=10)
    
    ttk.Button(button_frame, text="Разблокировать", command=perform_unban).pack(side="left", padx=5)
    ttk.Button(button_frame, text="Отмена", command=unban_window.destroy).pack(side="left", padx=5)
    
    unban_window.bind('<Return>', lambda e: perform_unban())

def check_rate_limit(src_ip):
    now = time.time()
    q = packet_times[src_ip]
    q.append(now)
    while q and now - q[0] > RATE_LIMIT_WINDOW:
        q.popleft()
    if len(q) > RATE_LIMIT_COUNT:
        gui_log(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Детектор: rate-limit для {src_ip} ({len(q)} pkt/{RATE_LIMIT_WINDOW}s)")
        return True, f"Rate limit превышен ({len(q)} пакетов за {RATE_LIMIT_WINDOW}с)"
    return False, "Rate limit превышен"

def check_port_scan(src_ip, pkt):
    if TCP in pkt:
        dst_port = pkt[TCP].dport
        port_scan_attempts[src_ip].add(dst_port)
        
        if len(port_scan_attempts[src_ip]) > PORT_SCAN_THRESHOLD:
            gui_log(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Детектор: сканирование портов от {src_ip} ({len(port_scan_attempts[src_ip])} различных портов)")
            return True, f"Сканирование портов ({len(port_scan_attempts[src_ip])} различных портов)"
    return False, "Подозрительная проверка портов"

def check_large_packets(src_ip, pkt):
    pkt_len = len(pkt)
    if pkt_len > LARGE_PACKET_SIZE:
        large_packets_count[src_ip] += 1
        if large_packets_count[src_ip] > 5:
            gui_log(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Детектор: большие пакеты от {src_ip} ({large_packets_count[src_ip]} пакетов > {LARGE_PACKET_SIZE} байт)")
            return True, f"Подозрительно большие пакеты ({large_packets_count[src_ip]} пакетов > {LARGE_PACKET_SIZE} байт)"
    return False, "Частая отправка больших пакетов"

def check_suspicious_patterns(src_ip, pkt):
    if ICMP in pkt:
        now = time.time()
        icmp_key = f"{src_ip}_icmp"
        if icmp_key not in packet_times:
            packet_times[icmp_key] = deque()
        
        q = packet_times[icmp_key]
        q.append(now)
        while q and now - q[0] > 2.0:  
            q.popleft()
        
        if len(q) > 30:  
            gui_log(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Детектор: ICMP flood от {src_ip} ({len(q)} пакетов за 2с)")
            return True, f"ICMP flood ({len(q)} пакетов за 2с)" 
    
    return False, "Flood атака"

def send_icmp_unreachable(pkt, reason):
    try:
        if IP in pkt:
            icmp_pkt = IP(dst=pkt[IP].src, src=pkt[IP].dst)/ICMP(type=3, code=3)
            send(icmp_pkt, verbose=0)
            gui_log(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] ICMP Destination Unreachable отправлен {pkt[IP].src}. Причина: {reason}")
    except Exception as e:
        gui_log(f"[!] Ошибка отправки ICMP: {e}")

def packet_callback(pkt):
    if IP in pkt:
        src_ip = pkt[IP].src
        dst_ip = pkt[IP].dst
        pkt_len = len(pkt)
        
        if src_ip in _banned_ips:
            return

        proto_info = ""
        if TCP in pkt:
            proto_info = f" TCP[{pkt[TCP].sport}->{pkt[TCP].dport}]"
        elif UDP in pkt:
            proto_info = f" UDP[{pkt[UDP].sport}->{pkt[UDP].dport}]"
        elif ICMP in pkt:
            proto_info = " ICMP"
        
        gui_log(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Пакет: {src_ip} -> {dst_ip} len={pkt_len}{proto_info}")

        block_reason = ""
        
        should_block, reason = check_rate_limit(src_ip)
        if should_block:
            block_reason = reason

        if not block_reason:
            should_block, reason = check_port_scan(src_ip, pkt)
            if should_block:
                block_reason = reason
        
        if not block_reason:
            should_block, reason = check_large_packets(src_ip, pkt)
            if should_block:
                block_reason = reason
        
        if not block_reason:      
            should_block, reason = check_suspicious_patterns(src_ip, pkt)      
            if should_block:      
                block_reason = reason      

        if block_reason:      
            gui_log(f"[!] Обнаружена подозрительная активность от {src_ip}: {block_reason}")      
            send_icmp_unreachable(pkt, block_reason)      
            # Вместо автоматической блокировки добавляем в список подозрительных      
            add_suspicious_ip(src_ip, block_reason)      
            return
def start_sniffer():    
    try:      
        gui_log(f"[+] Запуск сниффера на интерфейсе {INTERFACE}")      
        sniff(iface=INTERFACE, prn=packet_callback, store=0)    
    except Exception as e:      
        gui_log(f"[!] Ошибка сниффера: {e}")
        
sniffer_thread = threading.Thread(target=start_sniffer, daemon=True)
sniffer_thread.start()
root.after(5000, periodic_update) 
gui_log(f"[+] Traffic Guard запущен на интерфейсе {INTERFACE}")
gui_log(f"[+] Настройки детекции:")
gui_log(f"[+]   - Rate limit: {RATE_LIMIT_COUNT} пакетов за {RATE_LIMIT_WINDOW} секунд")
gui_log(f"[+]   - Сканирование портов: {PORT_SCAN_THRESHOLD} различных портов")
gui_log(f"[+]   - Большие пакеты: {LARGE_PACKET_SIZE}+ байт")
gui_log(f"[+]   - ICMP flood: 30+ пакетов за 2 секунды")
gui_log(f"[+] Ожидание трафика...")

def on_closing():    
    if messagebox.askokcancel("Выход", "Завершить работу Traffic Guard?"):      
        gui_log("[+] Текущие правила iptables:")      
        result = subprocess.run(["iptables", "-L", "INPUT", "-n"], capture_output=True, text=True)      
        gui_log(result.stdout)      
        root.destroy()
        
root.protocol("WM_DELETE_WINDOW", on_closing)
root.mainloop()