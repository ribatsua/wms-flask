# voice_helper.py
import pygame
import threading
import time
import os

class VoiceHelper:
    def __init__(self):
        self.initialized = False
        self.init_audio()
    
    def init_audio(self):
        """初始化音频系统"""
        try:
            pygame.mixer.init()
            self.initialized = True
            print("音频系统初始化成功")
        except Exception as e:
            print(f"音频系统初始化失败: {e}")
            self.initialized = False
    
    def play_sound(self, sound_type):
        """播放提示音"""
        if not self.initialized:
            return
        
        # 使用线程播放音频，避免阻塞UI
        thread = threading.Thread(target=self._play_sound_thread, args=(sound_type,))
        thread.daemon = True
        thread.start()
    
    def _play_sound_thread(self, sound_type):
        """在单独线程中播放音频"""
        try:
            if sound_type == "success":
                # 播放成功提示音
                pygame.mixer.music.load(self.generate_beep_sound(440, 200))  # A4
            elif sound_type == "error":
                # 播放错误提示音
                pygame.mixer.music.load(self.generate_beep_sound(220, 300))  # A3
            elif sound_type == "scan":
                # 播放扫描提示音
                pygame.mixer.music.load(self.generate_beep_sound(880, 100))  # A5
            
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                time.sleep(0.1)
        except Exception as e:
            print(f"播放音频失败: {e}")
    
    def generate_beep_sound(self, frequency, duration):
        """生成简单的蜂鸣声"""
        import wave as wave_module
        import struct
        import tempfile
        
        sample_rate = 44100
        num_samples = int(sample_rate * duration / 1000)
        
        # 生成正弦波
        audio_data = []
        for i in range(num_samples):
            # 计算正弦波值
            # 使用简单的正弦波生成方法
            import math
            value = 0.5 * (2 ** 15 - 1) * math.sin(2 * math.pi * frequency * i / sample_rate)
            
            # 确保值在范围[-32767, 32767]内
            value = max(-32767, min(32767, int(value)))
            
            # 转换为16位PCM格式
            audio_data.append(struct.pack('h', value))
        
        # 保存为临时文件
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.wav')
        
        with wave_module.open(temp_file.name, 'wb') as f:
            f.setnchannels(1)  # 单声道
            f.setsampwidth(2)  # 16位
            f.setframerate(sample_rate)
            f.writeframes(b''.join(audio_data))
        
        return temp_file.name
    
    def speak_text(self, text):
        """朗读文本（使用系统TTS）"""
        if not self.initialized:
            return
        
        # 使用线程朗读文本，避免阻塞UI
        thread = threading.Thread(target=self._speak_text_thread, args=(text,))
        thread.daemon = True
        thread.start()
    
    def _speak_text_thread(self, text):
        """在单独线程中朗读文本"""
        try:
            # 尝试使用pyttsx3
            import pyttsx3
            engine = pyttsx3.init()
            engine.say(text)
            engine.runAndWait()
        except Exception as e1:
            print(f"使用pyttsx3朗读文本失败: {e1}")
            
            # 如果pyttsx3不可用，尝试使用win32com（仅Windows）
            try:
                import win32com.client
                speaker = win32com.client.Dispatch("SAPI.SpVoice")
                speaker.Speak(text)
            except Exception as e2:
                print(f"使用win32com朗读文本失败: {e2}")
                
                # 如果都不可用，则忽略
                print(f"TTS不可用，无法朗读: {text}")