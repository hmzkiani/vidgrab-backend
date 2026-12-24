---
title: VidGrab Backend
emoji: ⬇️
colorFrom: blue
colorTo: purple
sdk: docker
app_port: 7860
pinned: false
---

# VidGrab Backend (free hosting package)

Ye upar wali frontmatter Hugging Face Spaces (Docker) ke liye hai.
Render ke liye `render.yaml` bhi isi folder mein hai.
Dono mein se ek choose karna hai — signup aur deploy Hamza khud karega,
abhi koi account create nahi kiya gaya aur kuch deploy nahi hua.

## Is package mein kya hai

- `app.py` — wahi prototype backend (yt-dlp + ffmpeg), CORS on,
  `PORT` environment variable se chalta hai, `0.0.0.0` par bind hota hai.
- `index.html` — wahi simple dark design, API same address se connect hoti hai.
- `Dockerfile` — python + ffmpeg + nodejs + yt-dlp.
- `render.yaml` — Render free web service ki config.
- `requirements.txt` — yt-dlp.

## Option 1: Hugging Face Spaces (pehle ye try karna behtar hai)

Asal limits aur risk:

- Free CPU Space milta hai, aam tor par Render free se zyada RAM/CPU,
  is liye video merge/transcode asaan hota hai.
- Space kuch arsa istemal na ho to so/pause ho sakta hai; pehla user
  jagane ka intezar karega (kuch minute bhi lag sakte hain).
- Datacenter IP hai, is liye YouTube "bot" samajh kar rok sakta hai.
  TikTok/Facebook/Instagram/X public videos ke chance zyada hain.
- Space public hota hai, code sab ko nazar aata hai.
- Sab se bara risk: agar platform ki policy ko downloader tool pasand
  na aaye to Space/account band ho sakta hai. Isi liye website par
  "sirf apni ya ijazat wali public videos" wazeh likha hai.

Signup steps (Hamza ke liye):

1. huggingface.co par ja kar free account banao (email verify karo).
2. Upar right side profile se **New Space** choose karo.
3. Space ka naam rakho, misal `vidgrab-backend`.
4. SDK mein **Docker** select karo, template **Blank** rakho.
5. Visibility **Public** rakho (free CPU ke liye aam tor par yahi hota hai).
6. Space ban jane ke baad **Files** tab mein is folder ki files upload karo:
   `Dockerfile`, `app.py`, `index.html`, `requirements.txt`, `README.md`.
7. Build complete hone ka intezar karo. Space ka address milega, misal
   `https://username-vidgrab-backend.hf.space`
8. Browser mein `ADDRESS/api/health` khol kar check karo — `ok: true` aana chahiye.
9. Wahi address Blogger theme ke `API_BASE` mein dalna hai.

## Option 2: Render free web service

Asal limits aur risk:

- Free service takreeban 15 minute istemal na ho to so jati hai.
  Agla user aaye to jagane mein takreeban 1 minute ya zyada lag sakta hai.
- Free RAM/CPU kam hai (takreeban 512 MB RAM), bari high-quality video
  merge/transcode par slow ya fail ho sakti hai.
- Mahine ke free hours aur bandwidth ki limit hai; video file server se
  guzarti hai is liye bandwidth jaldi kharch hoti hai.
- Datacenter IP par YouTube bot-wall ka wahi risk hai.
- Policy risk bhi wahi hai: host downloader ko rokay to service band
  ho sakti hai.

Signup steps (Hamza ke liye):

1. render.com par free account banao.
2. Code pehle GitHub repo mein dalna parega (Render GitHub se deploy karta hai).
3. Render dashboard mein **New > Web Service** choose karo, repo select karo.
4. Runtime **Docker** rakho, plan **Free** choose karo.
5. `render.yaml` repo mein ho to settings khud parh li jati hain.
6. Deploy complete ho to address milega, misal
   `https://vidgrab-backend.onrender.com`
7. `ADDRESS/api/health` check karo, phir wahi address Blogger theme ke
   `API_BASE` mein dalo.

## Blogger se connect karna

Backend ka address milne ke baad Blogger theme (`blogger-theme.xml`) mein
ye line badalni hai:

```js
const API_BASE = "https://tumhara-backend-address";
```

Phir theme dobara Blogger par upload karni hai. Us se pehle website par
saaf message aayega ke download service abhi connect nahi hui — koi fake
download nahi chalega.

## Local test

Docker available ho to:

```bash
docker build -t vidgrab-backend .
docker run -p 7860:7860 vidgrab-backend
```

Phir `http://127.0.0.1:7860/api/health` kholo.
Docker na ho to seedha: `PORT=7860 python app.py`
(yt-dlp aur ffmpeg pehle se installed hone chahiye).
