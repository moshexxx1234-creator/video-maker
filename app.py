from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image, ImageDraw, ImageFont
from bidi.algorithm import get_display
import subprocess, requests, os, uuid, textwrap, traceback, re

app = FastAPI()

@app.get("/")
def health():
    return {"status": "ok"}

def clean_hebrew(text):
    return re.sub(r'[^\u0590-\u05FFa-zA-Z0-9\s.,!?\'"\-:;()]', '', text).strip()

def add_hebrew_caption(img_path, text, out_path):
    img = Image.open(img_path).convert("RGBA").resize((720, 1280))
    txt_layer = Image.new("RGBA", img.size, (255, 255, 255, 0))
    draw = ImageDraw.Draw(txt_layer)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSansHebrew-Bold.ttf", 48)
    except:
        font = ImageFont.load_default()
    clean_txt = clean_hebrew(text)
    lines = textwrap.wrap(clean_txt, width=22)
    y_text = 920
    for line in lines:
        bidi_line = get_display(line)
        bbox = draw.textbbox((0, 0), bidi_line, font=font)
        w = bbox[2] - bbox[0]
        x_text = (720 - w) / 2
        for dx in [-4, 0, 4]:
            for dy in [-4, 0, 4]:
                draw.text((x_text + dx, y_text + dy), bidi_line, font=font, fill=(0, 0, 0, 255))
        draw.text((x_text, y_text), bidi_line, font=font, fill=(255, 255, 255, 255))
        y_text += 62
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

        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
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
                fb = requests.get(fb_url, params={"random": i + 20}, timeout=20)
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
