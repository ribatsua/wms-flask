import qrcode
from PIL import Image, ImageDraw, ImageFont
import os
import platform
import json
import urllib.parse

class QRGenerator:
    def __init__(self):
        # 不需要创建根目录下的qr_codes文件夹，因为二维码现在只保存到static/qr_codes文件夹中
        
        # 根据操作系统选择中文字体
        self.chinese_font = self.get_chinese_font()
    
    def get_chinese_font(self, font_size=12):
        """获取中文字体"""
        system = platform.system()
        
        if system == "Windows":
            font_paths = [
                "C:/Windows/Fonts/simhei.ttf",
                "C:/Windows/Fonts/simsun.ttc", 
                "C:/Windows/Fonts/msyh.ttc",
            ]
        elif system == "Darwin":
            font_paths = [
                "/System/Library/Fonts/PingFang.ttc",
                "/System/Library/Fonts/STHeiti Light.ttc",
            ]
        else:
            font_paths = [
                "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
                "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
            ]
        
        for font_path in font_paths:
            if os.path.exists(font_path):
                try:
                    return ImageFont.truetype(font_path, font_size)
                except:
                    continue
        
        return ImageFont.load_default()
    
    def generate_qr_code(self, shelf, category, model, description=""):
        """生成包含物品信息的二维码"""
        # 使用冒号分隔格式，与扫码界面的解析代码一致
        data_str = f"{shelf}:{category}:{model}:{description}"
        
        print(f"生成的二维码数据: {data_str}")  # 调试信息
        
        # 生成二维码
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(data_str)
        qr.make(fit=True)
        
        # 创建二维码图片
        qr_img = qr.make_image(fill_color="black", back_color="white")
        
        # 添加文字说明
        display_text = f"货架: {shelf}\n类别: {category}\n型号: {model}"
        img_with_text = self.add_text_to_qr(qr_img, display_text)
        
        # 不要在这里保存文件，而是由调用者保存到static/qr_codes文件夹中
        filename = f"{shelf}_{category}_{model}.png".replace("/", "_").replace("\\", "_")
        
        return filename, img_with_text
    
    def add_text_to_qr(self, qr_img, text):
        """在二维码下方添加文字"""
        if qr_img.mode != 'RGB':
            qr_img = qr_img.convert('RGB')
        
        qr_width, qr_height = qr_img.size
        text_height = 80
        new_height = qr_height + text_height
        
        new_img = Image.new('RGB', (qr_width, new_height), 'white')
        new_img.paste(qr_img, (0, 0))
        
        draw = ImageDraw.Draw(new_img)
        font = self.chinese_font
        
        lines = text.split('\n')
        for i, line in enumerate(lines):
            bbox = draw.textbbox((0, 0), line, font=font)
            text_width = bbox[2] - bbox[0]
            x = (qr_width - text_width) // 2
            y = qr_height + 10 + i * 20
            draw.text((x, y), line, fill="black", font=font)
        
        return new_img