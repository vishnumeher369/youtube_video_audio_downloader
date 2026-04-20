import os
import tempfile
import atexit
import yt_dlp
import imageio_ffmpeg
from flask import Flask, request, send_file, render_template_string, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

# Garbage collection for temporary files
TEMP_DIRS = []

def cleanup():
    for d in TEMP_DIRS:
        try:
            if os.path.exists(d):
                import shutil
                shutil.rmtree(d)
        except Exception as e:
            print(f"Cleanup error for {d}: {e}")

atexit.register(cleanup)

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/info", methods=["POST"])
def get_info():
    url = request.json.get("url")
    if not url:
        return jsonify({"error": "No URL provided"}), 400

    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return jsonify({
                "title": info.get("title", "Unknown Video"),
                "thumbnail": info.get("thumbnail"),
                "duration": info.get("duration"),
                "duration_string": format_duration(info.get("duration")),
            })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/download", methods=["POST"])
def download():
    data = request.json
    url = data.get("url")
    fmt = data.get("format", "mp4")
    start = data.get("start", "00:00:00")
    end = data.get("end")

    if not url:
        return jsonify({"error": "No URL provided"}), 400

    # Create temporary directory for this download
    temp_dir = tempfile.mkdtemp()
    TEMP_DIRS.append(temp_dir)
    
    ffmpeg_path = imageio_ffmpeg.get_ffmpeg_exe()
    
    # Download sections works by specifying a pattern
    # format: "*start-end"
    section_pattern = f"*{start}-{end}"
    
    ydl_opts = {
        'ffmpeg_location': ffmpeg_path,
        'outtmpl': os.path.join(temp_dir, '%(title)s.%(ext)s'),
        'download_sections': [{'start_time': None, 'end_time': None, 'title': 'section'}], # Placeholder
    }
    
    # Correcting the download sections logic
    # yt-dlp uses --download-sections which we can pass in params
    # Or we can use the 'download_sections' key in opts
    
    # For simplicity and reliability with trimming, we'll use:
    # 1. Download
    # 2. Trim using ffmpeg postprocessor
    
    if fmt == "mp3":
        ydl_opts.update({
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
        })
    else:
        ydl_opts.update({
            'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        })

    # Add trimming
    if start or end:
        # Actually, yt-dlp has a built-in way to download sections using the '*' syntax in the section field
        ydl_opts['download_sections'] = [{
            'start_time': parse_time(start),
            'end_time': parse_time(end) if end else None,
            'title': 'Trimmed Section'
        }]
        ydl_opts['force_keyframes_at_cuts'] = True

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
            
            # If mp3, the filename extension needs to be adjusted
            if fmt == "mp3":
                filename = os.path.splitext(filename)[0] + ".mp3"
            
            if not os.path.exists(filename):
                # Sometimes yt-dlp adds suffix or changes path
                files = os.listdir(temp_dir)
                if files:
                    filename = os.path.join(temp_dir, files[0])
                else:
                    return jsonify({"error": "File not found after download"}), 500

            return send_file(filename, as_attachment=True)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

def parse_time(time_str):
    if not time_str: return 0
    try:
        parts = time_str.split(':')
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        elif len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        else:
            return int(parts[0])
    except:
        return 0

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5003))
    app.run(host="0.0.0.0", port=port)
