from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps
from PyQt6.QtCore import QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QDragEnterEvent, QDropEvent, QIcon, QImage, QMouseEvent, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStatusBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR))
CONFIG_PATH = APP_DIR / "watermark_settings.json"
APP_ICON_PATH = RESOURCE_DIR / "icon.png"

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
PLACEHOLDER_SIZE = (1200, 900)


@dataclass
class WatermarkSettings:
    text: str = "Sample Watermark"
    text_color: str = "#ffffff"
    font_size_percent: int = 5
    font_weight: int = 400
    x_percent: int = 50
    y_percent: int = 50
    opacity: int = 190
    horizontal_align: str = "center"
    edge_padding_percent: int = 5


@dataclass(frozen=True)
class TextMetrics:
    width: int
    height: int
    offset_x: int
    offset_y: int


def load_settings() -> WatermarkSettings:
    if not CONFIG_PATH.exists():
        return WatermarkSettings()
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        valid_names = {field.name for field in fields(WatermarkSettings)}
        if "font_size" in data and "font_size_percent" not in data:
            data["font_size_percent"] = max(1, min(30, round(data["font_size"] / 12)))
        cleaned_data = {key: value for key, value in data.items() if key in valid_names}
        if "font_weight" in cleaned_data:
            cleaned_data["font_weight"] = clamp_font_weight(cleaned_data["font_weight"])
        return WatermarkSettings(**{**asdict(WatermarkSettings()), **cleaned_data})
    except (OSError, TypeError, json.JSONDecodeError):
        return WatermarkSettings()


def save_settings(settings: WatermarkSettings) -> None:
    CONFIG_PATH.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2), encoding="utf-8")


def find_noto_sans_tc() -> Path | None:
    candidates = [
        RESOURCE_DIR / "assets" / "fonts" / "NotoSansTC-VariableFont_wght.ttf",
        APP_DIR / "assets" / "fonts" / "NotoSansTC-VariableFont_wght.ttf",
        RESOURCE_DIR / "NotoSansTC-VariableFont_wght.ttf",
        RESOURCE_DIR / "fonts" / "NotoSansTC-VariableFont_wght.ttf",
        APP_DIR / "NotoSansTC-VariableFont_wght.ttf",
        APP_DIR / "fonts" / "NotoSansTC-VariableFont_wght.ttf",
        RESOURCE_DIR / "NotoSansCJKtc-Regular.otf",
        RESOURCE_DIR / "NotoSansCJKtc-Regular.ttf",
        RESOURCE_DIR / "fonts" / "NotoSansTC-Regular.ttf",
        RESOURCE_DIR / "fonts" / "NotoSansCJKtc-Regular.otf",
        RESOURCE_DIR / "fonts" / "NotoSansCJKtc-Regular.ttf",
        APP_DIR / "NotoSansCJKtc-Regular.otf",
        APP_DIR / "NotoSansCJKtc-Regular.ttf",
        APP_DIR / "fonts" / "NotoSansTC-Regular.ttf",
        APP_DIR / "fonts" / "NotoSansCJKtc-Regular.otf",
        APP_DIR / "fonts" / "NotoSansCJKtc-Regular.ttf",
        Path("C:/Windows/Fonts/NotoSansTC-Regular.ttf"),
        Path("C:/Windows/Fonts/NotoSansCJKtc-Regular.otf"),
        Path("C:/Windows/Fonts/msjh.ttc"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def clamp_font_weight(weight: object) -> int:
    try:
        numeric_weight = int(weight)
    except (TypeError, ValueError):
        numeric_weight = 400
    return max(100, min(900, numeric_weight))


def load_watermark_font(font_path: Path | None, font_size: int, font_weight: int) -> ImageFont.ImageFont:
    if not font_path:
        return ImageFont.load_default()
    font = ImageFont.truetype(str(font_path), font_size)
    try:
        font.set_variation_by_axes([clamp_font_weight(font_weight)])
    except (AttributeError, OSError, ValueError):
        pass
    return font


def open_image(path: Path) -> Image.Image:
    return ImageOps.exif_transpose(Image.open(path)).convert("RGBA")


def text_metrics(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, stroke_width: int = 2) -> TextMetrics:
    bbox = draw.textbbox((0, 0), text or " ", font=font, stroke_width=stroke_width)
    return TextMetrics(
        width=bbox[2] - bbox[0],
        height=bbox[3] - bbox[1],
        offset_x=bbox[0],
        offset_y=bbox[1],
    )


def scaled_font_size(image: Image.Image, settings: WatermarkSettings) -> int:
    return max(8, round(min(image.size) * settings.font_size_percent / 100))


def padded_axis_position(size: int, box_size: int, percent: int, padding_pixels: int) -> int:
    start = min(padding_pixels, max(0, size - box_size))
    end = max(start, size - box_size - padding_pixels)
    return round(start + (end - start) * percent / 100)


def edge_padding_pixels(image: Image.Image, settings: WatermarkSettings) -> int:
    return round(min(image.size) * settings.edge_padding_percent / 100)


def text_position(image: Image.Image, text_width: int, text_height: int, settings: WatermarkSettings) -> tuple[int, int]:
    pad = edge_padding_pixels(image, settings)
    if settings.horizontal_align == "left":
        x = pad
    elif settings.horizontal_align == "right":
        x = image.width - text_width - pad
    elif settings.horizontal_align == "center":
        x = round((image.width - text_width) / 2)
    else:
        x = padded_axis_position(image.width, text_width, settings.x_percent, pad)
    y = padded_axis_position(image.height, text_height, settings.y_percent, pad)
    return max(0, x), max(0, y)


def apply_watermark(image: Image.Image, settings: WatermarkSettings, font_path: Path | None) -> Image.Image:
    base = image.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (255, 255, 255, 0))
    draw = ImageDraw.Draw(overlay)

    try:
        font_size = scaled_font_size(base, settings)
        font = load_watermark_font(font_path, font_size, settings.font_weight)
    except OSError:
        font = ImageFont.load_default()

    text = settings.text or " "
    metrics = text_metrics(draw, text, font)
    x, y = text_position(base, metrics.width, metrics.height, settings)
    alpha = max(0, min(255, settings.opacity))
    text_color = QColor(settings.text_color)
    if not text_color.isValid():
        text_color = QColor("#ffffff")
    draw.text(
        (x - metrics.offset_x, y - metrics.offset_y),
        text,
        font=font,
        fill=(text_color.red(), text_color.green(), text_color.blue(), alpha),
        stroke_width=2,
        stroke_fill=(0, 0, 0, alpha),
    )
    return Image.alpha_composite(base, overlay)


def create_placeholder_image() -> Image.Image:
    image = Image.new("RGBA", PLACEHOLDER_SIZE, (38, 43, 48, 255))
    draw = ImageDraw.Draw(image)
    width, height = PLACEHOLDER_SIZE
    for x in range(0, width, 120):
        draw.line((x, 0, x, height), fill=(58, 65, 72, 255), width=1)
    for y in range(0, height, 120):
        draw.line((0, y, width, y), fill=(58, 65, 72, 255), width=1)
    draw.rectangle((0, 0, width - 1, height - 1), outline=(114, 123, 132, 255), width=4)
    hint = "拖拉圖片到這裡"
    try:
        font_path = find_noto_sans_tc()
        font = ImageFont.truetype(str(font_path), 48) if font_path else ImageFont.load_default()
    except OSError:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), hint, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    draw.text(
        ((width - text_width) / 2 - bbox[0], (height - text_height) / 2 - bbox[1]),
        hint,
        font=font,
        fill=(210, 215, 221, 180),
    )
    return image


def pixmap_from_image(image: Image.Image) -> QPixmap:
    rgba = image.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    qimage = QImage(data, rgba.width, rgba.height, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(qimage.copy())


class PreviewLabel(QLabel):
    def __init__(self, on_position_changed):
        super().__init__()
        self.setAcceptDrops(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(360, 260)
        self.setText("拖拉照片到這裡")
        self.setStyleSheet(
            "QLabel { background: #f3f3f3; color: #5f6368; border: 1px solid #d0d0d0; border-radius: 8px; }"
        )
        self._pixmap: QPixmap | None = None
        self._text_rect = QRect()
        self._safe_rect = QRect()
        self._dragging_text = False
        self._on_position_changed = on_position_changed

    def set_preview(self, pixmap: QPixmap, text_rect: QRect, safe_rect: QRect) -> None:
        self._pixmap = pixmap
        self._text_rect = text_rect
        self._safe_rect = safe_rect
        self.setText("")
        self.update()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        window = self.window()
        if not hasattr(window, "load_files"):
            return
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        window.load_files(paths)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._text_rect.contains(event.position().toPoint()):
            self._dragging_text = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if not self._dragging_text or not self._pixmap:
            return
        preview_rect = self._draw_rect()
        if preview_rect.width() <= 0 or preview_rect.height() <= 0:
            return
        x_percent = round((event.position().x() - preview_rect.left()) * 100 / preview_rect.width())
        y_percent = round((event.position().y() - preview_rect.top()) * 100 / preview_rect.height())
        self._on_position_changed(max(0, min(100, x_percent)), max(0, min(100, y_percent)))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._dragging_text = False
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def paintEvent(self, event) -> None:
        if not self._pixmap:
            super().paintEvent(event)
            return
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#f3f3f3"))
        draw_rect = self._draw_rect()
        painter.drawPixmap(draw_rect, self._pixmap)
        if not self._safe_rect.isNull():
            pen = QPen(QColor(0, 120, 212, 120), 2, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawRect(self._safe_rect)
        if not self._text_rect.isNull():
            painter.setPen(QPen(QColor("#0078d4"), 2))
            painter.drawRect(self._text_rect)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        window = self.window()
        if hasattr(window, "_render_preview"):
            window._render_preview()

    def _draw_rect(self, pixmap: QPixmap | None = None) -> QRect:
        target = pixmap or self._pixmap
        if not target:
            return QRect()
        scaled = target.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        left = (self.width() - scaled.width()) // 2
        top = (self.height() - scaled.height()) // 2
        return QRect(left, top, scaled.width(), scaled.height())


class ThumbnailItem(QWidget):
    selected = pyqtSignal(object)
    removed = pyqtSignal(object)

    def __init__(self, path: Path):
        super().__init__()
        self.path = path
        self.setFixedSize(112, 86)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            """
            ThumbnailItem {
                background: #ffffff;
                border: 1px solid #d6d6d6;
                border-radius: 7px;
            }
            ThumbnailItem[active="true"] {
                border: 2px solid #0078d4;
            }
            """
        )

        self.image_label = QLabel(self)
        self.image_label.setGeometry(6, 6, 100, 74)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("background: #f3f3f3; border-radius: 5px;")
        self.image_label.setPixmap(self._thumbnail_pixmap(path))

        remove_button = QToolButton(self)
        remove_button.setText("X")
        remove_button.setToolTip("從這次批次移除")
        remove_button.setGeometry(86, 4, 22, 22)
        remove_button.setStyleSheet(
            """
            QToolButton {
                background: rgba(32, 32, 32, 180);
                color: white;
                border: none;
                border-radius: 11px;
                font-size: 9pt;
                font-weight: 700;
            }
            QToolButton:hover {
                background: #d13438;
            }
            """
        )
        remove_button.clicked.connect(lambda: self.removed.emit(self.path))
        self.set_active(False)

    def _thumbnail_pixmap(self, path: Path) -> QPixmap:
        try:
            image = open_image(path)
            image.thumbnail((100, 74), Image.Resampling.LANCZOS)
            canvas = Image.new("RGBA", (100, 74), (243, 243, 243, 255))
            x = (canvas.width - image.width) // 2
            y = (canvas.height - image.height) // 2
            canvas.alpha_composite(image, (x, y))
            return pixmap_from_image(canvas)
        except OSError:
            pixmap = QPixmap(100, 74)
            pixmap.fill(QColor("#f3f3f3"))
            return pixmap

    def set_active(self, active: bool) -> None:
        self.setProperty("active", active)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.path)


class WatermarkWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.last_saved_settings = asdict(self.settings)
        self.font_path = find_noto_sans_tc()
        self.current_paths: list[Path] = []
        self.selected_path: Path | None = None
        self.current_image: Image.Image | None = None
        self.current_preview: Image.Image | None = None
        self.thumbnail_items: dict[Path, ThumbnailItem] = {}
        self.settings_save_timer = QTimer(self)
        self.settings_save_timer.setSingleShot(True)
        self.settings_save_timer.timeout.connect(self._save_settings_now)

        self.setWindowTitle("Photo Watermark")
        self.setMinimumSize(1040, 720)
        self.resize(1040, 700)
        self._build_ui()
        self._sync_controls()
        self._render_preview()
        self.statusBar().showMessage(self._font_status())

    def _build_ui(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background: #f9f9f9;
                color: #1f1f1f;
                font-family: "Segoe UI", "Microsoft JhengHei UI", sans-serif;
                font-size: 13pt;
            }
            QLabel {
                background: transparent;
                color: #2b2b2b;
            }
            QLineEdit {
                background: #ffffff;
                border: 1px solid #c8c8c8;
                border-radius: 6px;
                padding: 8px 10px;
                min-height: 44px;
            }
            QLineEdit:focus {
                border: 2px solid #0078d4;
            }
            QPushButton {
                background: #ffffff;
                border: 1px solid #c8c8c8;
                border-radius: 6px;
                padding: 9px 14px;
                min-height: 34px;
            }
            QPushButton:hover {
                background: #f3f3f3;
                border-color: #9d9d9d;
            }
            QPushButton:pressed {
                background: #e5e5e5;
            }
            QPushButton#PrimaryButton {
                background: #0078d4;
                border-color: #0078d4;
                color: #ffffff;
                font-weight: 600;
            }
            QPushButton#PrimaryButton:hover {
                background: #106ebe;
                border-color: #106ebe;
            }
            QSlider::groove:horizontal {
                height: 4px;
                background: #d7d7d7;
                border-radius: 2px;
            }
            QSlider:horizontal {
                min-height: 34px;
                padding-left: 4px;
                padding-right: 4px;
            }
            QSlider::sub-page:horizontal {
                background: #0078d4;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #ffffff;
                border: 2px solid #0078d4;
                width: 18px;
                height: 18px;
                margin: -7px 0;
                border-radius: 10px;
            }
            QStatusBar {
                background: #f3f3f3;
                color: #4b4b4b;
                font-size: 11pt;
            }
            QScrollArea {
                background: transparent;
                border: none;
            }
            """
        )
        root = QWidget()
        layout = QHBoxLayout(root)
        self.root_layout = layout
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(18)

        preview_column = QWidget()
        preview_column.setMinimumWidth(360)
        preview_column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.preview_column = preview_column
        preview_layout = QVBoxLayout(preview_column)
        self.preview_layout = preview_layout
        preview_layout.setContentsMargins(0, 0, 0, 0)
        preview_layout.setSpacing(12)

        self.preview = PreviewLabel(self._set_position_from_preview)
        preview_layout.addWidget(self.preview, 1)

        self.thumbnail_strip = QWidget()
        self.thumbnail_strip_layout = QHBoxLayout(self.thumbnail_strip)
        self.thumbnail_strip_layout.setContentsMargins(4, 4, 4, 4)
        self.thumbnail_strip_layout.setSpacing(8)
        self.thumbnail_strip_layout.addStretch(1)

        self.thumbnail_scroll = QScrollArea()
        self.thumbnail_scroll.setWidgetResizable(True)
        self.thumbnail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.thumbnail_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.thumbnail_scroll.setFixedHeight(106)
        self.thumbnail_scroll.setWidget(self.thumbnail_strip)
        preview_layout.addWidget(self.thumbnail_scroll)

        layout.addWidget(preview_column, 1)

        panel = QWidget()
        self.panel = panel
        panel.setObjectName("ControlPanel")
        panel.setStyleSheet(
            """
            QWidget#ControlPanel {
                background: #ffffff;
                border: 1px solid #e2e2e2;
                border-radius: 8px;
            }
            """
        )
        panel.setMinimumWidth(300)
        panel.setMaximumWidth(420)
        panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        controls = QVBoxLayout(panel)
        self.controls_layout = controls
        controls.setContentsMargins(18, 18, 18, 18)
        controls.setSpacing(14)

        open_button = QPushButton("選擇照片")
        open_button.clicked.connect(self._choose_files)
        export_button = QPushButton("確認輸出")
        export_button.setObjectName("PrimaryButton")
        export_button.clicked.connect(self._export_images)

        self.text_input = QLineEdit()
        self.text_input.setMinimumHeight(48)
        self.text_input.textChanged.connect(self._settings_changed)

        self.color_button = QPushButton()
        self.color_button.setMinimumHeight(42)
        self.color_button.clicked.connect(self._choose_text_color)

        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setRange(1, 30)
        self.size_slider.valueChanged.connect(self._settings_changed)

        self.weight_slider = QSlider(Qt.Orientation.Horizontal)
        self.weight_slider.setRange(100, 900)
        self.weight_slider.setSingleStep(50)
        self.weight_slider.setPageStep(100)
        self.weight_slider.valueChanged.connect(self._settings_changed)

        self.x_slider = QSlider(Qt.Orientation.Horizontal)
        self.x_slider.setRange(0, 100)
        self.x_slider.valueChanged.connect(self._settings_changed)

        self.align_select = QComboBox()
        self.align_select.addItem("靠左", "left")
        self.align_select.addItem("置中", "center")
        self.align_select.addItem("靠右", "right")
        self.align_select.addItem("自訂", "custom")
        self.align_select.currentIndexChanged.connect(self._settings_changed)

        self.y_slider = QSlider(Qt.Orientation.Horizontal)
        self.y_slider.setRange(0, 100)
        self.y_slider.valueChanged.connect(self._settings_changed)

        self.padding_slider = QSlider(Qt.Orientation.Horizontal)
        self.padding_slider.setRange(0, 20)
        self.padding_slider.valueChanged.connect(self._settings_changed)

        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(40, 255)
        self.opacity_slider.valueChanged.connect(self._settings_changed)

        self.size_value = QLabel()
        self.weight_value = QLabel()
        self.x_value = QLabel()
        self.y_value = QLabel()
        self.padding_value = QLabel()
        self.opacity_value = QLabel()
        for value_label in (
            self.size_value,
            self.weight_value,
            self.x_value,
            self.y_value,
            self.padding_value,
            self.opacity_value,
        ):
            value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            value_label.setMinimumWidth(78)
            value_label.setStyleSheet("color: #5f6368; font-size: 11pt;")

        form = QFormLayout()
        self.form = form
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(13)
        form.addRow("浮水印文字", self.text_input)
        form.addRow("文字顏色", self.color_button)
        form.addRow("文字大小比例", self._slider_row(self.size_slider, self.size_value))
        form.addRow("字重", self._slider_row(self.weight_slider, self.weight_value))
        form.addRow("水平對齊", self.align_select)
        form.addRow("自訂水平位置", self._slider_row(self.x_slider, self.x_value))
        form.addRow("邊界留白", self._slider_row(self.padding_slider, self.padding_value))
        form.addRow("垂直位置", self._slider_row(self.y_slider, self.y_value))
        form.addRow("透明度", self._slider_row(self.opacity_slider, self.opacity_value))

        self.file_label = QLabel("尚未載入照片")
        self.file_label.setWordWrap(True)
        self.file_label.setStyleSheet("color: #4b4b4b; font-size: 11pt;")
        self.font_label = QLabel(self._font_status())
        self.font_label.setWordWrap(True)
        self.font_label.setStyleSheet("color: #6b6b6b; font-size: 10pt;")

        controls.addWidget(open_button)
        controls.addLayout(form)
        controls.addWidget(self.file_label)
        controls.addWidget(self.font_label)
        controls.addStretch(1)
        controls.addWidget(export_button)

        panel_scroll = QScrollArea()
        self.panel_scroll = panel_scroll
        panel_scroll.setWidgetResizable(True)
        panel_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        panel_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        panel_scroll.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        panel_scroll.setWidget(panel)
        layout.addWidget(panel_scroll, 0)

        self.setCentralWidget(root)
        self.setStatusBar(QStatusBar())
        self._apply_responsive_layout()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_responsive_layout()

    def _apply_responsive_layout(self) -> None:
        if not hasattr(self, "root_layout"):
            return
        width = self.width()
        height = self.height()
        compact = width <= 1100
        roomy = width >= 1180

        outer_margin = 10 if compact else 18
        outer_spacing = 10 if compact else 18
        panel_margin = 12 if compact else 18
        panel_spacing = 10 if compact else 14
        preview_min_width = 300 if compact else 360
        preview_min_height = 260
        panel_width = max(300, min(420 if roomy else 380, round(width * (0.34 if roomy else 0.38))))
        panel_min_width = 284 if compact else 300
        thumbnail_height = 94 if height < 620 else 106
        wrap_rows = compact or panel_width < 340

        self.root_layout.setContentsMargins(outer_margin, outer_margin, outer_margin, outer_margin)
        self.root_layout.setSpacing(outer_spacing)
        self.preview_column.setMinimumWidth(preview_min_width)
        self.preview.setMinimumSize(preview_min_width, preview_min_height)
        self.preview_layout.setSpacing(8 if compact else 12)
        self.thumbnail_scroll.setFixedHeight(thumbnail_height)
        self.panel_scroll.setMinimumWidth(panel_min_width)
        self.panel_scroll.setMaximumWidth(panel_width)
        self.panel.setMinimumWidth(panel_min_width - 2)
        self.panel.setMaximumWidth(panel_width - 2)
        self.panel.setMinimumHeight(self.panel.sizeHint().height())
        self.controls_layout.setContentsMargins(panel_margin, panel_margin, panel_margin, panel_margin)
        self.controls_layout.setSpacing(panel_spacing)
        self.form.setHorizontalSpacing(8 if compact else 12)
        self.form.setVerticalSpacing(12 if wrap_rows else 13)
        self.form.setRowWrapPolicy(
            QFormLayout.RowWrapPolicy.WrapAllRows if wrap_rows else QFormLayout.RowWrapPolicy.DontWrapRows
        )
        for value_label in (
            self.size_value,
            self.weight_value,
            self.x_value,
            self.y_value,
            self.padding_value,
            self.opacity_value,
        ):
            value_label.setMinimumWidth(58 if wrap_rows else 78)

    def _slider_row(self, slider: QSlider, value_label: QLabel) -> QWidget:
        row = QWidget()
        row.setMinimumHeight(42)
        row.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        slider.setMinimumHeight(34)
        slider.setMinimumWidth(120)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(4, 4, 2, 4)
        layout.setSpacing(10)
        layout.addWidget(slider, 1)
        layout.addWidget(value_label, 0)
        return row

    def _sync_controls(self) -> None:
        controls = (
            self.text_input,
            self.color_button,
            self.size_slider,
            self.weight_slider,
            self.x_slider,
            self.align_select,
            self.padding_slider,
            self.y_slider,
            self.opacity_slider,
        )
        for control in controls:
            control.blockSignals(True)
        self.text_input.setText(self.settings.text)
        self._update_color_button()
        self.size_slider.setValue(self.settings.font_size_percent)
        self.weight_slider.setValue(clamp_font_weight(self.settings.font_weight))
        self.x_slider.setValue(self.settings.x_percent)
        align_index = self.align_select.findData(self.settings.horizontal_align)
        self.align_select.setCurrentIndex(align_index if align_index >= 0 else 1)
        self.padding_slider.setValue(self.settings.edge_padding_percent)
        self.y_slider.setValue(self.settings.y_percent)
        self.opacity_slider.setValue(self.settings.opacity)
        for control in controls:
            control.blockSignals(False)
        self._update_value_labels()

    def _font_status(self) -> str:
        if self.font_path and "NotoSans" in self.font_path.name:
            return f"字型：{self.font_path.name}"
        if self.font_path:
            return f"字型：找不到 Noto Sans TC，暫用 {self.font_path.name}"
        return "字型：找不到 Noto Sans TC，請放到 fonts/NotoSansTC-Regular.ttf"

    def _choose_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "選擇照片",
            str(APP_DIR),
            "Images (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff)",
        )
        self.load_files([Path(file) for file in files])

    def load_files(self, paths: list[Path]) -> None:
        image_paths = [path for path in paths if path.suffix.lower() in SUPPORTED_EXTENSIONS and path.exists()]
        if not image_paths:
            QMessageBox.warning(self, "無法載入", "請拖拉或選擇支援的圖片檔。")
            return
        self.current_paths = image_paths
        self.selected_path = image_paths[0]
        self.current_image = open_image(self.selected_path)
        count = len(image_paths)
        self.file_label.setText(f"已載入：{image_paths[0].name}" + (f"\n批次：共 {count} 張" if count > 1 else ""))
        self._rebuild_thumbnails()
        self._render_preview()

    def _select_thumbnail(self, path: Path) -> None:
        if path not in self.current_paths:
            return
        self.selected_path = path
        try:
            self.current_image = open_image(path)
        except OSError as error:
            QMessageBox.warning(self, "無法載入", str(error))
            return
        self.file_label.setText(f"已載入：{path.name}" + (f"\n批次：共 {len(self.current_paths)} 張" if len(self.current_paths) > 1 else ""))
        self._update_thumbnail_selection()
        self._render_preview()

    def _remove_thumbnail(self, path: Path) -> None:
        self.current_paths = [current_path for current_path in self.current_paths if current_path != path]
        if self.selected_path == path:
            self.selected_path = self.current_paths[0] if self.current_paths else None
            self.current_image = open_image(self.selected_path) if self.selected_path else None
        self._rebuild_thumbnails()
        if self.selected_path:
            self.file_label.setText(
                f"已載入：{self.selected_path.name}"
                + (f"\n批次：共 {len(self.current_paths)} 張" if len(self.current_paths) > 1 else "")
            )
        else:
            self.file_label.setText("尚未載入照片")
        self._render_preview()

    def _rebuild_thumbnails(self) -> None:
        while self.thumbnail_strip_layout.count():
            item = self.thumbnail_strip_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.thumbnail_items = {}
        for path in self.current_paths:
            item = ThumbnailItem(path)
            item.selected.connect(self._select_thumbnail)
            item.removed.connect(self._remove_thumbnail)
            self.thumbnail_items[path] = item
            self.thumbnail_strip_layout.addWidget(item)
        self.thumbnail_strip_layout.addStretch(1)
        self._update_thumbnail_selection()

    def _update_thumbnail_selection(self) -> None:
        for path, item in self.thumbnail_items.items():
            item.set_active(path == self.selected_path)

    def _settings_changed(self) -> None:
        self.settings = WatermarkSettings(
            text=self.text_input.text(),
            text_color=self._normalized_text_color(),
            font_size_percent=self.size_slider.value(),
            font_weight=clamp_font_weight(self.weight_slider.value()),
            x_percent=self.x_slider.value(),
            y_percent=self.y_slider.value(),
            opacity=self.opacity_slider.value(),
            horizontal_align=self.align_select.currentData(),
            edge_padding_percent=self.padding_slider.value(),
        )
        self._update_value_labels()
        if self._settings_are_dirty():
            self._schedule_settings_save()
        self._render_preview()

    def _choose_text_color(self) -> None:
        initial_color = QColor(self._normalized_text_color())
        color = QColorDialog.getColor(initial_color, self, "選擇文字顏色")
        if not color.isValid():
            return
        self.settings.text_color = color.name()
        self._update_color_button()
        self._settings_changed()

    def _normalized_text_color(self) -> str:
        color = QColor(getattr(self.settings, "text_color", "#ffffff"))
        return color.name() if color.isValid() else "#ffffff"

    def _update_color_button(self) -> None:
        color = self._normalized_text_color()
        self.color_button.setText(color.upper())
        self.color_button.setStyleSheet(
            f"""
            QPushButton {{
                background: {color};
                color: {self._contrast_text_color(color)};
                border: 1px solid #8f8f8f;
                border-radius: 6px;
                padding: 9px 14px;
                min-height: 34px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                border-color: #0078d4;
            }}
            """
        )

    def _contrast_text_color(self, color_name: str) -> str:
        color = QColor(color_name)
        brightness = (color.red() * 299 + color.green() * 587 + color.blue() * 114) / 1000
        return "#000000" if brightness > 145 else "#ffffff"

    def _settings_are_dirty(self) -> bool:
        return asdict(self.settings) != self.last_saved_settings

    def _schedule_settings_save(self) -> None:
        self.settings_save_timer.start(500)

    def _save_settings_now(self) -> None:
        if not self._settings_are_dirty():
            return
        save_settings(self.settings)
        self.last_saved_settings = asdict(self.settings)

    def closeEvent(self, event) -> None:
        self.settings_save_timer.stop()
        self._save_settings_now()
        super().closeEvent(event)

    def _update_value_labels(self) -> None:
        source_image = self.current_image or create_placeholder_image()
        self.size_value.setText(f"{self.size_slider.value()}% / {scaled_font_size(source_image, self.settings)}px")
        self.weight_value.setText(str(clamp_font_weight(self.weight_slider.value())))
        self.x_value.setText(f"{self.x_slider.value()}%")
        self.y_value.setText(f"{self.y_slider.value()}%")
        self.padding_value.setText(f"{self.padding_slider.value()}%")
        self.opacity_value.setText(str(self.opacity_slider.value()))

    def _set_position_from_preview(self, x_percent: int, y_percent: int) -> None:
        self.x_slider.blockSignals(True)
        self.y_slider.blockSignals(True)
        self.align_select.blockSignals(True)
        self.x_slider.setValue(x_percent)
        self.y_slider.setValue(y_percent)
        custom_index = self.align_select.findData("custom")
        self.align_select.setCurrentIndex(custom_index)
        self.x_slider.blockSignals(False)
        self.y_slider.blockSignals(False)
        self.align_select.blockSignals(False)
        self._settings_changed()

    def _render_preview(self) -> None:
        source_image = self.current_image or create_placeholder_image()
        self._update_value_labels()
        self.current_preview = apply_watermark(source_image, self.settings, self.font_path)
        pixmap = pixmap_from_image(self.current_preview)
        text_rect = self._preview_text_rect(pixmap, source_image)
        safe_rect = self._preview_safe_rect(pixmap, source_image)
        self.preview.set_preview(pixmap, text_rect, safe_rect)

    def _preview_text_rect(self, pixmap: QPixmap, source_image: Image.Image) -> QRect:
        canvas = Image.new("RGBA", source_image.size)
        draw = ImageDraw.Draw(canvas)
        try:
            font_size = scaled_font_size(source_image, self.settings)
            font = load_watermark_font(self.font_path, font_size, self.settings.font_weight)
        except OSError:
            font = ImageFont.load_default()
        metrics = text_metrics(draw, self.settings.text or " ", font)
        image_x, image_y = text_position(source_image, metrics.width, metrics.height, self.settings)

        draw_rect = self.preview._draw_rect(pixmap)
        scale = draw_rect.width() / pixmap.width() if pixmap.width() else 1
        return QRect(
            draw_rect.left() + round(image_x * scale),
            draw_rect.top() + round(image_y * scale),
            max(1, round(metrics.width * scale)),
            max(1, round(metrics.height * scale)),
        )

    def _preview_safe_rect(self, pixmap: QPixmap, source_image: Image.Image) -> QRect:
        draw_rect = self.preview._draw_rect(pixmap)
        scale = draw_rect.width() / pixmap.width() if pixmap.width() else 1
        pad = edge_padding_pixels(source_image, self.settings)
        left = draw_rect.left() + round(pad * scale)
        top = draw_rect.top() + round(pad * scale)
        width = max(1, round((source_image.width - pad * 2) * scale))
        height = max(1, round((source_image.height - pad * 2) * scale))
        return QRect(left, top, width, height)

    def _export_images(self) -> None:
        if not self.current_paths:
            QMessageBox.information(self, "尚未載入", "請先拖拉或選擇照片。")
            return
        self._save_settings_now()
        export_dirs: set[Path] = set()
        try:
            for source in self.current_paths:
                image = open_image(source)
                watermarked = apply_watermark(image, self.settings, self.font_path)
                export_dir = source.parent / "exports"
                export_dir.mkdir(exist_ok=True)
                export_dirs.add(export_dir)
                output_path = export_dir / source.name
                self._save_image(watermarked, output_path)
        except OSError as error:
            QMessageBox.critical(self, "輸出失敗", str(error))
            return
        target = self._export_target_message(export_dirs)
        self.statusBar().showMessage(f"完成輸出：{target}")
        QMessageBox.information(self, "完成", f"已輸出 {len(self.current_paths)} 張照片。\n{target}")

    def _export_target_message(self, export_dirs: set[Path]) -> str:
        if len(export_dirs) == 1:
            return str(next(iter(export_dirs)))
        return f"已輸出到 {len(export_dirs)} 個來源資料夾的 exports"

    def _save_image(self, image: Image.Image, output_path: Path) -> None:
        suffix = output_path.suffix.lower()
        if suffix in {".jpg", ".jpeg"}:
            image.convert("RGB").save(output_path, quality=95, subsampling=0)
        else:
            image.save(output_path)


def main() -> int:
    app = QApplication(sys.argv)
    if APP_ICON_PATH.exists():
        app.setWindowIcon(QIcon(str(APP_ICON_PATH)))
    window = WatermarkWindow()
    if APP_ICON_PATH.exists():
        window.setWindowIcon(QIcon(str(APP_ICON_PATH)))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())



