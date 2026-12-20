# Split Studio Cloud Server (`Python + FastAPI + yt-dlp + FFmpeg`)

Is server ki wajah se aapke mobile phone ki storage nahi bharti — lambi video server par temporarily merge hoti hai aur aapko sirf **final `.mp4`** milti hai.

## Render.com par Deploy Karne Ke Steps (Free / Easy)
1. Is folder ko extract karke ek **GitHub repository** mein upload karein (`SplitStudioServer`).
2. [render.com](https://render.com) par login karein → **New + → Web Service**.
3. Apna GitHub repo select karein (`SplitStudioServer`).
4. Environment: **Docker** (khud detect ho jayega).
5. **Create Web Service** par click karein (3–4 min mein live ho jayega).
6. Upar jo link mile (jaise `https://splitstudio-server.onrender.com`), usay copy kar lein.
7. Check karne ke liye browser mein `https://<your-link>/health` kholein — `{"status":"ok"}` aayega.

## Endpoints
- `GET /health` — Server status check
- `POST /merge` — Multipart form (`video_url`, `reaction_file`, `aspect_ratio`, `camera_mode`, `split_pct`, `auto_duck`) → returns `splitstudio_final.mp4`
