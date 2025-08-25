import cv2
import time
from datetime import datetime

url = "rtsp://admin:12345qQ!@192.168.0.110:554/cam/realmonitor?channel=1&subtype=1"

while True:
    cap = cv2.VideoCapture(url)
    ret, frame = cap.read()
    if ret:
        filename = datetime.now().strftime("%Y%m%d_%H%M%S.jpg")
        cv2.imwrite(filename, frame)
    cap.release()
    time.sleep(5)
