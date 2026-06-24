"""
utils/firmware_defaults.py
Doc DEFAULT_CONFIG ngay tu file nguon esp32_firmware/config.py de hien thi
o man hinh Settings, KHONG duplicate hang so qua tay (tranh truong hop
sua code firmware roi quen sua ban sao o desktop -> 2 noi lech nhau).

Khong the `import` truc tiep file config.py cua firmware vi file do dung
`import ujson as json` (chi co tren MicroPython, khong co tren CPython
thuong) -> thay vao do doc file nhu text va parse bang module `ast` de
lay rieng gia tri literal cua DEFAULT_CONFIG (an toan hon eval()).
"""
import ast
import os

_FW_CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "esp32_firmware", "config.py",
)


def load_firmware_defaults():
    """Tra ve dict DEFAULT_CONFIG (vd {"wifi": {...}, "gpio": {...}, ...})
    doc truc tiep tu esp32_firmware/config.py. Tra ve {} neu khong doc
    duoc (vd thieu file khi desktop app duoc dong goi rieng le)."""
    try:
        with open(_FW_CONFIG_PATH, "r", encoding="utf-8") as f:
            source = f.read()
        tree = ast.parse(source)
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "DEFAULT_CONFIG":
                        return ast.literal_eval(node.value)
    except (OSError, SyntaxError, ValueError):
        pass
    return {}
