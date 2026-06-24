"""
boot.py
Toi gian: chi thiet lap nhung gi can truoc khi main.py chay.
Khong khoi tao WiFi/hardware o day (de main.py lam, de tap trung logic
va de debug qua REPL khi can).
"""
import gc
import esp

esp.osdebug(None)
gc.collect()
