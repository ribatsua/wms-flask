import cv2
import threading
from pyzbar import pyzbar

class Camera:
    def __init__(self, camera_id=0, resolution=(640, 480)):
        self.camera_id = camera_id
        self.resolution = resolution
        self.camera = None
        self.frame = None
        self.running = False
        self.thread = None
        self.last_scanned_code = None
        self.last_scan_time = 0  # 上次扫描时间，用于防抖
        self.scan_interval = 3000  # 扫描间隔，3秒
        import time
        self.last_scan_time = time.time() * 1000  # 初始化时设置为当前时间
        
    def initialize(self):
        """初始化摄像头"""
        try:
            # 首先尝试释放任何可能存在的摄像头资源
            if self.camera:
                self.camera.release()
                self.camera = None
                
            # 尝试不同的摄像头初始化方法
            # 方法1: 使用DirectShow（Windows专用）
            self.camera = cv2.VideoCapture(self.camera_id, cv2.CAP_DSHOW)
            
            # 检查摄像头是否成功打开
            if not self.camera.isOpened():
                print(f"使用DirectShow无法打开摄像头 {self.camera_id}")
                # 方法2: 使用默认的摄像头API
                self.camera = cv2.VideoCapture(self.camera_id)
                
                if not self.camera.isOpened():
                    print(f"使用默认API也无法打开摄像头 {self.camera_id}")
                    return False
            
            # 设置摄像头分辨率
            self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, self.resolution[0])
            self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, self.resolution[1])
            
            # 提高摄像头捕获速度
            self.camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.camera.set(cv2.CAP_PROP_FPS, 30)
            
            # 验证分辨率是否设置成功
            actual_width = self.camera.get(cv2.CAP_PROP_FRAME_WIDTH)
            actual_height = self.camera.get(cv2.CAP_PROP_FRAME_HEIGHT)
            print(f"摄像头 {self.camera_id} 初始化成功，分辨率: {actual_width}x{actual_height}")
            
            return True
        except Exception as e:
            print(f"摄像头初始化失败: {e}")
            import traceback
            traceback.print_exc()  # 打印详细的错误栈
            # 确保在异常情况下释放摄像头资源
            if self.camera:
                self.camera.release()
                self.camera = None
            return False
    
    def start(self):
        """启动摄像头捕获线程"""
        try:
            if not self.camera:
                if not self.initialize():
                    print("摄像头初始化失败，无法启动")
                    return False
            
            self.running = True
            self.thread = threading.Thread(target=self.capture_loop)
            self.thread.start()
            print("摄像头线程已启动")
            return True
        except Exception as e:
            print(f"启动摄像头失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def stop(self):
        """停止摄像头捕获"""
        try:
            # 首先设置运行状态为False
            self.running = False
            
            # 等待线程结束
            if self.thread:
                self.thread.join(timeout=3)  # 等待线程结束，最多3秒
                self.thread = None
            
            # 释放摄像头资源
            if self.camera:
                try:
                    self.camera.release()
                except Exception as release_err:
                    print(f"释放摄像头资源时出错: {release_err}")
                finally:
                    self.camera = None
            
            # 清空帧数据
            self.frame = None
            
            # 重置扫描状态
            self.last_scanned_code = None
            
            print("摄像头已成功停止并释放所有资源")
            return True
            
        except Exception as e:
            print(f"停止摄像头失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def capture_loop(self):
        """摄像头捕获循环"""
        while self.running:
            ret, frame = self.camera.read()
            if ret:
                self.frame = frame
                
                # 在此处进行二维码扫描
                self.scan_qr_code(frame)
    
    def scan_qr_code(self, frame):
        """扫描二维码（带防抖处理）"""
        import time
        
        # 检查扫描间隔是否满足
        current_time = time.time() * 1000  # 转换为毫秒
        if current_time - self.last_scan_time < self.scan_interval:
            return
        
        # 转换为灰度图像
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # 使用pyzbar解码二维码
        barcodes = pyzbar.decode(gray)
        
        if barcodes:
            # 提取第一个二维码数据
            barcode = barcodes[0]
            barcode_data = barcode.data.decode('utf-8')
            barcode_type = barcode.type
            
            # 保存最后扫描到的二维码
            self.last_scanned_code = barcode_data
            
            # 更新最后扫描时间
            self.last_scan_time = current_time
            
            # 绘制二维码边界框
            (x, y, w, h) = barcode.rect
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
            
            # 绘制二维码数据
            text = f'{barcode_data} ({barcode_type})'
            cv2.putText(frame, text, (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
    
    def get_frame(self):
        """获取摄像头当前帧"""
        if self.frame is not None:
            # 将帧转换为JPEG格式
            ret, jpeg = cv2.imencode('.jpg', self.frame)
            if ret:
                return jpeg.tobytes()
        return None
    
    def get_last_scanned_code(self):
        """获取最后扫描到的二维码"""
        return self.last_scanned_code
    
    def set_camera_id(self, camera_id):
        """设置摄像头ID"""
        self.camera_id = camera_id
        
        # 如果摄像头正在运行，则重启
        if self.running:
            self.stop()
            self.start()
    
    def set_resolution(self, resolution):
        """设置摄像头分辨率"""
        self.resolution = resolution
        
        # 如果摄像头正在运行，则重启
        if self.running:
            self.stop()
            self.start()