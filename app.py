from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import FileResponse
from PIL import Image, ImageDraw, ImageFont
import subprocess, requests, os, uuid, textwrap

app = FastAPI()

@app.get("/")
def health():
    return {"status": "ok"}

def add_hebrew_caption(img_path, text, out_path):
    img = Image.open(img_path).convert("RGBA").resize((1080, 1920))
    txt_layer = Image.new("RGBA", img.size, (255, 255, 255, 0))
    draw = ImageDraw.Draw(txt_layer)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSansHebrew-Bold.ttf", 64)
    except:
        font = ImageFont.load_default()
    lines = textwrap.wrap(text, width=22)
    y_text = 1420
    for line in lines:
        bidi_line = line[::-1]
        bbox = draw.textbbox((0, 0), bidi_line, font=font)
        w = bbox[2] - bbox[0]
        x_text = (1080 - w) / 2
        for dx in [-4, 0, 4]:
            for dy in [-4, 0, 4]:
                draw.text((x_text + dx, y_text + dy), bidi_line, font=font, fill=(0, 0, 0, 255))
        draw.text((x_text, y_text), bidi_line, font=font, fill=(255, 255, 255, 255))
        y_text += 80
    Image.alpha_composite(img, txt_layer).convert("RGB").save(out_path, "JPEG", quality=95)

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
    job = str(uuid.uuid4())
    os.makedirs(job, exist_ok=True)
    audio_path = f"{job}/audio.mp3"
    with open(audio_path, "wb") as f:
        f.write(await audio.read())

    imgs = [img1, img2, img3, img4]
    hebs = [heb1, heb2, heb3, heb4]
    img_paths = []
    for i, url in enumerate(imgs):
        raw_p = f"{job}/raw_{i}.jpg"
        cap_p = f"{job}/img_{i}.jpg"
        r = requests.get(url, timeout=45)
        with open(raw_p, "wb") as f:
            f.write(r.content)
        add_hebrew_caption(raw_p, hebs[i], cap_p)
        img_paths.append(cap_p)

    dur_cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", audio_path]
    total_dur = float(subprocess.check_output(dur_cmd).decode().strip())
    seg_dur = total_dur / 4.0

    clips = []
    for i, p in enumerate(img_paths):
        clip = f"{job}/clip_{i}.mp4"
        frames = int(seg_dur * 30)
        zoom = "zoom+0.002" if i % 2 == 0 else "if(eq(on,1),1.18,max(1.0,zoom-0.002))"
        vf = f"zoompan=z='{zoom}':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30"
        subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", p, "-vf", vf, "-t", str(seg_dur), "-c:v", "libx264", "-pix_fmt", "yuv420p", clip], check=True)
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
