from __future__ import annotations
import subprocess
from pathlib import Path
from .render import _probe_duration

def render_source_video(source_path: str | Path, voice_path: str | Path, subtitle_path: str | Path, output_path: str | Path, video_format: str, ffmpeg: str = "ffmpeg") -> Path:
    """Edit downloaded source footage with Vietnamese narration and burned-in subtitles."""
    if video_format not in {"long","short"}:
        raise ValueError("video_format must be long or short")
    source,voice,subtitles,output=map(Path,(source_path,voice_path,subtitle_path,output_path))
    for path in (source,voice,subtitles):
        if not path.is_file() or path.stat().st_size==0:
            raise FileNotFoundError(f"Thiếu media đầu vào: {path}")
    output.parent.mkdir(parents=True,exist_ok=True)
    width,height=(1920,1080) if video_format=="long" else (1080,1920)
    duration=_probe_duration(voice)
    escaped=str(subtitles.resolve()).replace("\\","/").replace(":","\\:")
    vf=f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps=25,setsar=1,format=yuv420p,subtitles='{escaped}'"
    command=[ffmpeg,"-y","-i",str(source),"-i",str(voice),"-t",f"{duration:.3f}","-vf",vf,"-map","0:v:0","-map","1:a:0","-c:v","libx264","-preset","veryfast","-crf","21","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-shortest","-movflags","+faststart",str(output)]
    result=subprocess.run(command,capture_output=True,text=True,timeout=1800,check=False)
    if result.returncode!=0 or not output.is_file() or output.stat().st_size==0:
        detail=(result.stderr or result.stdout or "FFmpeg render failed")[-3000:]
        raise RuntimeError(f"Dựng video nguồn thất bại: {detail}")
    return output
