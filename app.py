from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image, ImageDraw, ImageFont
import subprocess, requests, os, uuid, textwrap, traceback, re

app = FastAPI()

@app.get("/")
def health():
    return {"status": "ok"}

def fix_hebrew_bidi(text):
    allowed = "אבגדהוזחטיכלמנסעפצקרשתךםןףץABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 .,!?-:"
    clean = "".join(ch for ch in text if ch in allowed).strip()
    tokens = re.findall(r'[A-Za-z0-9]+|[^A-Za-z0-9]', clean)
    return "".join(reversed(tokens))

def add_hebrew_caption(img_path, text, out_path):
    img = Image.open(img_path).convert("RGBA").resize((720, 1280))
    txt_layer = Image.new("RGBA", img.size, (255, 255, 255, 0))
    draw = ImageDraw.Draw(txt_layer)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 44)
    allowed = "אבגדהוזחטיכלמנסעפצקרשתךםןףץABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 .,!?-:"
    clean_raw = "".join(ch for ch in text if ch in allowed).strip()
    lines = textwrap.wrap(clean_raw, width=22)
    y_text = 920
    for line in lines:
        visual_line = fix_hebrew_bidi(line)
        bbox = draw.textbbox((0, 0), visual_line, font=font)
        w = bbox[2] - bbox[0]
        x_text = (720 - w) / 2
        for dx in [-4, 0, 4]:
            for dy in [-4, 0, 4]:
                draw.text((x_text + dx, y_text + dy), visual_line, font=font, fill=(0, 0, 0, 255))
        draw.text((x_text, y_text), visual_line, font=font, fill=(255, 255, 255, 255))
        y_text += 58
    Image.alpha_composite(img, txt_layer).convert("RGB").save(out_path, "JPEG", quality=92)

@app.post("/render")
async def render_video(
    audio: UploadFile = File(...),
    img1: str = Form(...),
    img2: str = Form(...),
    img3: str = Form(...),
    img4: str = Form(...),
    heb1: str = Form(""),
    heb2: str = Form(""),
    heb3: str = Form(""),
    heb4: str = Form("")
):
    try:
        job = str(uuid.uuid4())
        os.makedirs(job, exist_ok=True)
        audio_path = f"{job}/audio.mp3"
        with open(audio_path, "wb") as f:
            f.write(await audio.read())

        headers = {"User-Agent": "Mozilla/5.0"}
        imgs = [img1, img2, img3, img4]
        hebs = [heb1, heb2, heb3, heb4]
        img_paths = []
        for i, url in enumerate(imgs):
            raw_p = f"{job}/raw_{i}.jpg"
            cap_p = f"{job}/img_{i}.jpg"
            try:
                r = requests.get(url, headers=headers, timeout=60)
                r.raise_for_status()
                with open(raw_p, "wb") as f:
                    f.write(r.content)
                Image.open(raw_p).verify()
            except Exception:
                fb_url = "https://picsum.photos" + "/720/1280"
                fb = requests.get(fb_url, params={"random": i + 50}, timeout=20)
                with open(raw_p, "wb") as f:
                    f.write(fb.content)
            add_hebrew_caption(raw_p, hebs[i], cap_p)
            img_paths.append(cap_p)

        dur_cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", audio_path]
        total_dur = float(subprocess.check_output(dur_cmd).decode().strip())
        seg_dur = total_dur / 4.0

        clips = []
        for i, p in enumerate(img_paths):
            clip = f"{job}/clip_{i}.mp4"
            subprocess.run([
                "ffmpeg", "-y", "-loop", "1", "-i", p,
                "-vf", "scale=720:1280,format=yuv420p",
                "-t", str(seg_dur), "-r", "24",
                "-c:v", "libx264", "-preset", "ultrafast", clip
            ], check=True)
            clips.append(clip)

        list_file = f"{job}/list.txt"
        with open(list_file, "w") as f:
            for c in clips:
                f.write(f"file '{os.path.abspath(c)}'\n")

        out_path = f"{job}/final.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file,
            "-i", audio_path, "-c:v", "copy", "-c:a", "aac", "-shortest", out_path
        ], check=True)

        return FileResponse(out_path, media_type="video/mp4", filename="short.mp4")
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e), "trace": traceback.format_exc()})
