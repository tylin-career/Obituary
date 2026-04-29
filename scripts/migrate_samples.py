"""一次性搬遷：把 input/N_input.jpg + output/N_output.jpg 複製進 samples/"""
import shutil
from pathlib import Path

BASE = Path(__file__).parent.parent
MAPPING = {
    1: "001_chen_boyan",
    2: "002_hou_quanfeng",
    3: "003_wu_yelin",
    4: "004_chen_liangxiong",
}

def main():
    for n, sid in MAPPING.items():
        dest = BASE / "samples" / sid
        dest.mkdir(parents=True, exist_ok=True)

        src_in  = BASE / "input"  / f"{n}_input.jpg"
        src_out = BASE / "output" / f"{n}_output.jpg"

        if src_in.exists():
            shutil.copy2(src_in,  dest / "input.jpg")
            print(f"[COPY] {src_in.name} -> samples/{sid}/input.jpg")
        else:
            print(f"[SKIP] {src_in} 不存在")

        if src_out.exists():
            shutil.copy2(src_out, dest / "output.jpg")
            print(f"[COPY] {src_out.name} -> samples/{sid}/output.jpg")
        else:
            print(f"[SKIP] {src_out} 不存在")

    print("[DONE] 搬遷完成。原始 input/ output/ 目錄保留不動。")

if __name__ == "__main__":
    main()
