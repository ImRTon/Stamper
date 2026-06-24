# Stamper

Windows desktop app for adding visible text stamps to photos. It is designed for ordinary photo labeling and batch text overlays, not invisible AI-generated image watermarking.

## Setup

```powershell
python -m pip install -r requirements.txt
```

If Windows does not already have Noto Sans TC, put the font in the project root or `fonts` folder:

```text
NotoSansCJKtc-Regular.otf
fonts/NotoSansCJKtc-Regular.otf
fonts/NotoSansTC-Regular.ttf
```

## Run

```powershell
.\run.bat
```

## Use

- Drag one or more photos into the preview area, or click `選擇照片`.
- Use the thumbnail browser below the preview to switch the current preview image, or click `X` to remove an image from the current batch.
- Enter the stamp text.
- Adjust relative text size, horizontal alignment, edge padding, vertical position, and opacity.
- Drag the blue text outline in the preview to reposition it directly.
- Click `確認輸出`.

Images are written to an `exports` folder next to each original image, using the original file name. If a file with the same name already exists in that `exports` folder, it is replaced.

The app remembers the last stamp text and settings in `watermark_settings.json`.

## Build

Create a standalone Windows executable:

```powershell
python -m pip install -r requirements.txt
python build_binary.py
```

The output is written to `dist\PhotoWatermark.exe`. The build script uses `icon.png` as both the app icon and bundled runtime icon, and includes `NotoSansCJKtc-Regular.otf` when it exists in the project root.
