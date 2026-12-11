🌐 **Ngôn ngữ:** **[English](README.md)** | **Tiếng Việt**

# 🛡️ Screen Protect — Màn Hình Bẫy Đồng Nghiệp (Honeypot Screen Lock)

[![CI](https://github.com/chabuuuu/screen-protect/actions/workflows/ci.yml/badge.svg)](https://github.com/chabuuuu/screen-protect/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Platforms](https://img.shields.io/badge/Platforms-Linux%20(Wayland%2FX11)%20%7C%20macOS%20%7C%20Windows-indigo.svg)](#cài-đặt--chạy-nhanh)

Ứng dụng **Honeypot Screen Lock** mã nguồn mở đa nền tảng (**Linux Wayland/X11, macOS, Windows**) giúp bắt quả tang đồng nghiệp táy máy mỗi khi bạn đi vệ sinh quên khóa máy — chặn đứng mọi thao tác trước khi kịp gõ bậy hay bấm `Enter` gửi tin nhắn vào group.

---

## 🎯 Tại sao cần "Lớp phủ trong suốt" thay vì app khóa thường?

- **Vấn đề:** Nếu đợi đồng nghiệp gõ phím hoặc click chuột rồi app mới mở cửa sổ cảnh báo, thì **cú bấm `Enter` hoặc click đầu tiên đó đã kịp gửi tin nhắn bậy vào Slack/Zalo/Messenger rồi**.
- **Giải pháp Honeypot:** Khi bạn bấm phím tắt gài bẫy, **Screen Protect** đếm ngược `2 giây` ân hạn để bạn rút tay, sau đó phủ một **lớp kính vô hình trong suốt toàn bộ các màn hình**. Nhìn bằng mắt thường máy như vẫn đang mở hớ hênh, nhưng **100% click chuột, cuộn chuột, rê chuột và phím bấm lạ bị nuốt sạch ngay từ mili-giây đầu tiên**.

```mermaid
stateDiagram-v2
    [*] --> DISARMED
    DISARMED --> ARMING : Phím tắt / CLI --arm / System Tray
    DISARMED --> ARMED : Tự gài khi rảnh (Idle) / Bluetooth rời xa / --arm-instant
    ARMING --> DISARMED : Hủy (Esc / Nút Hủy)
    ARMING --> ARMED : Hết thời gian ân hạn (2.0s)
    ARMED --> DISARMED : Gõ mã bí mật ("kame") hoặc Phím tắt bí mật
    ARMED --> TRIGGERED : Click / Cuộn / Rê chuột >= 15px / Phím lạ
    TRIGGERED --> DISARMED : Gõ mã bí mật hoặc Phím tắt bí mật
    TRIGGERED --> OS_LOCK : Cố bấm sai >= 5 lần hoặc Mất focus (Alt+Tab)
    ARMED --> OS_LOCK : Mất focus (Alt+Tab / Phím Meta)
```

---

## ✨ Tính năng đầy đủ

- **Lớp phủ trong suốt đa màn hình**: Che phủ toàn bộ màn hình (tự nhận khi cắm/rút màn hình phụ) với độ mờ cực nhỏ (`alpha=3` trên Linux/Windows, `alpha=14` trên macOS để hệ điều hành không cho click xuyên qua), kèm ngưỡng chống rung bàn (`15px`) tránh nổ nhầm.
- **Màn hình Meme `"TÔI BIẾT BẠN LÀ AI"` + Còi báo động**: Đụng vào máy là nhảy ngay tường cảnh báo chớp đèn đỏ/xanh + rung màn hình, xoay vòng ngẫu nhiên ảnh tĩnh (`PNG/JPG/WebP`) và ảnh động (`GIF`) (tích hợp sẵn 4 meme tiếng Việt), kèm còi báo động `alarm.wav` bật/tắt tùy ý.
- **Mở khóa bí mật (Ghost Passcode & Secret Hotkey)**:
  - **Khi chưa nổ bẫy (`ARMED`)**: Gõ đúng chuỗi bí mật (mặc định `kame`) → lớp phủ tắt êm ru, không hề nhảy meme.
  - **Khi đã nổ bẫy (`TRIGGERED`)**: Gõ chuỗi `kame` (tính theo hậu tố trượt — không bị cộng vào số lần phá bẫy) hoặc bấm tổ hợp bí mật `Ctrl+Alt+Shift+U` để tắt màn hình cảnh báo.
- **Chụp Webcam bắt quả tang (`CAUGHT IN 4K`) & Hồ sơ kẻ gian**: Tự động chụp ảnh mặt thủ phạm qua `PyQt6.QtMultimedia` (có fallback `opencv-python`), ghép trực tiếp lên màn hình meme, lưu ảnh và nhật ký phím bấm vào `incidents.json`, đồng thời báo cho bạn xem lại khi quay về.
- **Tự động gài bẫy chống quên**:
  - **System Idle**: Tự gài bẫy ngầm sau `60 giây` không đụng chuột/phím.
  - **Bluetooth Proximity**: Tùy chọn theo dõi điện thoại/tai nghe Bluetooth và tự gài bẫy khi bạn rời khỏi bàn.
- **Chốt chặn chống dân IT phá bẫy (OS Lock Fallback)**: Chặn `Alt+F4` / đóng cửa sổ, phát hiện mất focus (`Alt+Tab`, phím `Meta`) hoặc cố bấm sai quá `5` lần → tự động gọi **lệnh khóa màn hình thật của hệ điều hành**.

---

## 🚀 Cài đặt & Chạy nhanh

### 1. Cài từ mã nguồn (Khuyên dùng)

```bash
git clone https://github.com/chabuuuu/screen-protect.git
cd screen-protect
pip install -r requirements.txt
```

Cài đặt tích hợp thẳng vào máy (thêm lệnh `screen-protect` vào `~/.local/bin`, icon + menu ứng dụng, phím tắt KDE `Ctrl+Alt+Shift+L`, tự khởi chạy cùng hệ thống và bật ngay tiến trình chạy ngầm):

```bash
python3 -m screen_protect --install
# Hoặc trên Linux:
./screen-protect --install
```

Hoặc chạy thử trực tiếp không cần cài vào hệ thống:

```bash
python3 -m screen_protect --show
```

### 2. Cài qua `pip`

```bash
pip install .
# Tùy chọn thêm:
pip install ".[hotkeys]"          # Global hotkey trên X11 / macOS qua pynput
pip install ".[webcam-fallback]"  # Fallback chụp webcam bằng OpenCV
```

---

## ⌨️ Thiết lập phím tắt theo hệ điều hành

| Hệ điều hành | Cách hoạt động của phím tắt |
| :--- | :--- |
| **Linux (KDE Plasma Wayland)** | Lệnh `--install` tự động đăng ký `X-KDE-Shortcuts=Ctrl+Alt+Shift+L` trong `~/.local/share/applications/screen-protect.desktop`. |
| **Linux (GNOME / Hyprland / Sway)** | Tạo Custom Shortcut trong cài đặt hệ thống trỏ tới `~/.local/bin/screen-protect --arm`. |
| **Linux (X11)** | Cài `pynput` (`pip install pynput`) để dùng trực tiếp `Ctrl+Alt+Shift+L`, hoặc gắn Custom Shortcut tới `~/.local/bin/screen-protect --arm`. |
| **macOS** | Mở **Shortcuts** → **Run Shell Script** → `~/.local/bin/screen-protect --arm` rồi gắn phím tắt (cấp quyền Accessibility & Camera khi được hỏi). |
| **Windows 10/11** | Hoạt động trực tiếp qua Win32 `RegisterHotKey` (`Ctrl+Alt+Shift+L` & `Ctrl+Alt+Shift+U`). |

---

## 🛠️ Các lệnh CLI hỗ trợ

| Cờ lệnh | Chức năng |
| :--- | :--- |
| `--show` | Mở cửa sổ Bảng điều khiển |
| `--background` | Chạy ngầm trên khay hệ thống (dùng cho Autostart) |
| `--arm` | Gài bẫy (có 2s đếm ngược ân hạn) |
| `--arm-instant` | Gài bẫy tức thì không đếm ngược |
| `--disarm` | Tắt bẫy đang chạy |
| `--demo` | Xem thử màn hình Meme + Webcam + Còi báo động |
| `--evidence` | Mở **Hồ sơ kẻ gian** (xem ảnh webcam & nhật ký) |
| `--settings` | Mở hộp thoại **Cài đặt** |
| `--status` | In trạng thái JSON của tiến trình chạy ngầm |
| `--quit` | Thoát tiến trình chạy ngầm |
| `--install` | Cài đặt CLI, Menu, Icon, Autostart và khởi chạy nền |
| `--uninstall` | Gỡ tích hợp hệ thống (giữ lại `config.json` & `evidence/`) |

---

## 📚 Tài liệu chi tiết

- **[Hướng dẫn sử dụng & Cấu hình (`docs/USER_GUIDE.md`)](docs/USER_GUIDE.md)**
- **[Kiến trúc kỹ thuật (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md)**
- **[Hướng dẫn đóng góp (`CONTRIBUTING.md`)](CONTRIBUTING.md)**
- **[Bảo mật & Quyền riêng tư (`SECURITY.md`)](SECURITY.md)**
- **[Lịch sử phiên bản (`CHANGELOG.md`)](CHANGELOG.md)**

---

## 🧪 Chạy bộ kiểm thử tự động

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 -m unittest discover -s tests -v
```

---

## 📄 Giấy phép

Phát hành theo **[Giấy phép MIT](LICENSE)** © 2026 Ha Phu Thinh.
