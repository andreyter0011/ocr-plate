import tempfile
import cv2
import easyocr
import sqlite3
import os
import glob
from tkinter import *
from tkinter import messagebox, simpledialog, filedialog
from PIL import Image, ImageTk
import time
import threading
import pygetwindow as gw
import re

DB_FILE = "numbers.db"
image_folder = os.getcwd()
is_call_active = False
last_call_time = 0


# --- DB Functions ---
def init_db():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS plates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plate TEXT UNIQUE
        )
    """)
    conn.commit()
    conn.close()

def fetch_plates():
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT plate FROM plates ORDER BY id")
        return [p[0] for p in cursor.fetchall()]

def add_plate(plate):
    try:
        with sqlite3.connect(DB_FILE) as conn:
            cursor = conn.cursor()
            cursor.execute("INSERT INTO plates (plate) VALUES (?)", (plate,))
            conn.commit()
    except sqlite3.IntegrityError:
        messagebox.showerror("Ошибка", "Такой номер уже существует.")

def delete_plate(plate):
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM plates WHERE plate = ?", (plate,))
        conn.commit()

def update_plate(old_plate, new_plate):
    try:
        with sqlite3.connect(DB_FILE) as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE plates SET plate = ? WHERE plate = ?", (new_plate, old_plate))
            conn.commit()
    except sqlite3.IntegrityError:
        messagebox.showerror("Ошибка", "Новый номер уже существует.")

def check_plate_in_db(plate):
    with sqlite3.connect(DB_FILE) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM plates WHERE plate = ?", (plate,))
        return cursor.fetchone() is not None

# --- Call ---
def make_call_via_ahk(phone_number):
    global is_call_active, last_call_time

    if is_call_active or (time.time() - last_call_time < 60):
        print("Звонок не совершается: либо уже активен, либо прошло < 60 сек после предыдущего.")
        return

    is_call_active = True
    ahk_script = f"""
    Run, "C:\\Program Files\\Rostelecom\\VATS\\vats-client.exe"
    WinWait, Ростелеком ВАТС, , 1
    WinActivate
    Send, {phone_number}
    Sleep, 100
    Send, {{Enter}}
    Sleep, 10000
    Send, {{Esc}}
    """
    with tempfile.NamedTemporaryFile(delete=False, suffix=".ahk", mode='w', encoding='utf-8') as f:
        f.write(ahk_script)
        script_path = f.name

    try:
        os.startfile(script_path)
        print("Вызов инициирован.")
        time.sleep(5)  # ожидание завершения работы скрипта (Enter + ESC)
    except Exception as e:
        print("Ошибка вызова:", e)
    finally:
        os.remove(script_path)
        is_call_active = False
        last_call_time = time.time()
        
# --- GUI ---
def open_db_manager():
    window = Toplevel(root)
    window.title("Управление базой номеров")

    def refresh():
        listbox.delete(0, END)
        for plate in fetch_plates():
            listbox.insert(END, plate)

    def add():
        plate = entry.get().strip().upper()
        if plate:
            add_plate(plate)
            entry.delete(0, END)
            refresh()

    def delete():
        selected = listbox.curselection()
        if selected:
            plate = listbox.get(selected[0])
            if messagebox.askyesno("Подтвердите", f"Удалить {plate}?"):
                delete_plate(plate)
                refresh()

    def edit():
        selected = listbox.curselection()
        if selected:
            old_plate = listbox.get(selected[0])
            new_plate = simpledialog.askstring("Редактировать", "Новый номер:", initialvalue=old_plate)
            if new_plate:
                update_plate(old_plate, new_plate.strip().upper())
                refresh()

    frame = Frame(window)
    frame.pack(padx=10, pady=10)
    entry = Entry(frame, width=30)
    entry.grid(row=0, column=0)
    Button(frame, text="Добавить", command=add).grid(row=0, column=1)
    listbox = Listbox(frame, width=40)
    listbox.grid(row=1, column=0, columnspan=2, pady=5)
    Button(frame, text="Редактировать", command=edit).grid(row=2, column=0)
    Button(frame, text="Удалить", command=delete).grid(row=2, column=1)
    refresh()

def select_image_folder():
    global image_folder
    selected = filedialog.askdirectory()
    if selected:
        image_folder = selected
        messagebox.showinfo("Папка выбрана", f"Используется: {image_folder}")

def get_latest_image():
    files = []
    for ext in ('*.jpg', '*.jpeg', '*.png', '*.bmp'):
        files.extend(glob.glob(os.path.join(image_folder, ext)))
    if not files:
        return None
    return sorted(files, key=os.path.getmtime, reverse=True)[0]

def process_frame_from_video(frame, panel_full, panel_plate, label_result_local):
    img_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    img_resized = cv2.resize(img_rgb, (400, 300))
    imgtk = ImageTk.PhotoImage(Image.fromarray(img_resized))
    panel_full.config(image=imgtk)
    panel_full.image = imgtk

    results = reader.readtext(img_rgb, allowlist='АВЕКМНОРСТУХ0123456789', detail=1)
    if not results:
        return

    main_result = max(results, key=lambda r: len(r[1]))
    bbox, text, _ = main_result
    plate_text = normalize_text(text)
    if len(plate_text) < 4:
        return

    number_part = plate_text[1:4]
    found = check_plate_in_db(number_part)
    status = "НАЙДЕН" if found else "НЕ найден"

    if found:
        make_call_via_ahk("89314807028")

    x_min = int(min([p[0] for p in bbox]))
    y_min = int(min([p[1] for p in bbox]))
    x_max = int(max([p[0] for p in bbox]))
    y_max = int(max([p[1] for p in bbox]))
    cropped = cv2.resize(img_rgb[y_min:y_max, x_min:x_max], (400, 100))
    imgtk_crop = ImageTk.PhotoImage(Image.fromarray(cropped))

    panel_plate.config(image=imgtk_crop)
    panel_plate.image = imgtk_crop
    label_result_local.config(text=f"Номер: {plate_text}\nСтатус: {status}")

def is_russian_plate(text):
    # нормализация текста — только буквы и цифры
    text = normalize_text(text)
    return is_valid_russian_plate(text)

def is_valid_russian_plate(text):
    pattern = r"^[АВЕКМНОРСТУХ]{1}\d{3}[АВЕКМНОРСТУХ]{2}\d{2,3}$"
    return re.match(pattern, text) is not None

def normalize_text(text):
    text = text.upper().replace(" ", "")
    replacements = {
        'О': '0', 'O': '0',
        'I': '1', 'l': '1',
        'Z': '2', 'З': '3',
        'A': '4', 'А': '4',
        'S': '5', 'Б': '6',
        'Т': '7', 'T': '7',
        'В': '8', 'B': '8',
        'Г': '9', 'g': '9'
    }
    return ''.join(replacements.get(c, c) for c in text if c.isalnum())


def video_loop():
    def run():
        while True:
            cap = cv2.VideoCapture("rtsp://admin:12345@192.168.0.100:554/1/1")
            if cap.isOpened():
                ret, frame = cap.read()
                if ret:
                    process_frame_from_video(frame, panelA, panelB, label_result)
                cap.release()
            else:
                print("Ошибка подключения к 1-й RTSP камере.")
            time.sleep(0.1)
    threading.Thread(target=run, daemon=True).start()
 
def video_loop2():
    def run():
        while True:
            cap = cv2.VideoCapture("rtsp://admin:12345@192.168.0.100:554/1/1")
            if cap.isOpened():
                ret, frame = cap.read()
                if ret:
                    process_frame_from_video(frame, panelC, panelD, label_result2)
                cap.release()
            else:
                print("Ошибка подключения к 2-й RTSP камере.")
            time.sleep(0.1)
    threading.Thread(target=run, daemon=True).start()




def keep_vats_active():
    while True:
        try:
            windows = gw.getWindowsWithTitle('Ростелеком ВАТС')
            if windows:
                window = windows[0]
                if not window.isActive:
                    window.activate()
        except Exception as e:
            print("Ошибка активации ВАТС:", e)
        time.sleep(5)  # Проверять каждые 5 секунд

# --- Init ---
reader = easyocr.Reader(['ru', 'en'])
init_db()

root = Tk()
root.title("Автораспознавание номеров")

menubar = Menu(root)
settings = Menu(menubar, tearoff=0)
settings.add_command(label="Выбрать папку", command=select_image_folder)
settings.add_command(label="База номеров", command=open_db_manager)
menubar.add_cascade(label="Настройки", menu=settings)
root.config(menu=menubar)

panelA = Label(root)
panelA.pack(side="left", padx=10, pady=10)

panelB = Label(root)
panelB.pack(side="right", padx=10, pady=10)

panelC = Label(root)
panelC.pack(side="left", padx=10, pady=10)

panelD = Label(root)
panelD.pack(side="right", padx=10, pady=10)

label_result2 = Label(root, text="Ожидание...", font=("Arial", 14))
label_result2.pack(pady=10)


label_result = Label(root, text="Ожидание...", font=("Arial", 14))
label_result.pack(pady=10)

last_processed = None
video_loop()
video_loop2()
threading.Thread(target=keep_vats_active, daemon=True).start()
root.mainloop()


