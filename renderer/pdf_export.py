"""JPG / PDF 輸出"""
from pathlib import Path
from PIL import Image
import img2pdf


def save_jpg(img: Image.Image, output_path: str | Path, quality: int = 95) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(path), "JPEG", quality=quality, dpi=(300, 300))
    return path


def save_pdf(img: Image.Image, output_path: str | Path) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    # 先存暫時 JPG
    tmp_jpg = path.with_suffix(".tmp.jpg")
    img.save(str(tmp_jpg), "JPEG", quality=95, dpi=(300, 300))

    # 轉 PDF（A4 橫向 297×210mm）
    a4_landscape = (img2pdf.mm_to_pt(297), img2pdf.mm_to_pt(210))
    layout = img2pdf.get_layout_fun(a4_landscape)
    with open(str(path), "wb") as f:
        f.write(img2pdf.convert(str(tmp_jpg), layout_fun=layout))

    tmp_jpg.unlink(missing_ok=True)
    return path
