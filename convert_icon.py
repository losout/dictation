
from PIL import Image
import os

def convert_icon():
    try:
        img = Image.open("icon_modern.png")
        img.save("new_icon.ico", format='ICO', sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
        print("Icon converted successfully to new_icon.ico")
    except Exception as e:
        print(f"Error converting icon: {e}")

if __name__ == "__main__":
    convert_icon()
